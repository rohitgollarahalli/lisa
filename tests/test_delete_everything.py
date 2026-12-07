"""Issue #81: every file Lisa writes is listed on the privacy page and removed by delete."""

import os
from pathlib import Path

import pytest

from lisa_companion import cli, remind, vault
from lisa_companion.screening.measures import MEASURES
from lisa_companion.vault import Vault

PASS = "correct horse battery"
PRIVACY = (Path(__file__).parent.parent / "docs" / "privacy.md").read_text(encoding="utf-8")
symlinks = pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")


def _result():
    return MEASURES["phq9"].score([1] * 9, 0)


def _everything(directory):
    """A data folder holding every kind of file Lisa writes: history with a safety plan,
    the lock, and leftover temp copies of both history names."""
    history = Vault.create(PASS, directory)
    history.add(_result())
    history.set_safety_plan({"warning_signs": ["a"]})
    (directory / ".history.lisa.abc.tmp").write_bytes(b"x")
    (directory / ".history.mcv.abc.tmp").write_bytes(b"x")
    (directory / "history.mcv").write_bytes(b"x")
    (directory / vault.LOCK_NAME).write_bytes(b"")


# --- one source of truth ---------------------------------------------------------------


def test_every_file_a_writer_leaves_is_owned_and_listed(isolated_data_dir, fast_kdf):
    _everything(isolated_data_dir)
    on_disk = {p.name for p in isolated_data_dir.iterdir()}
    assert on_disk, "the writers left nothing: the test is not testing"
    assert on_disk == {p.name for p in vault.owned_files(isolated_data_dir)}
    assert all(vault.is_owned_name(name) for name in on_disk)


def test_privacy_page_lists_every_owned_name_and_reminder_file():
    for name in (*vault.OWNED_FILE_NAMES, *remind.REMINDER_FILE_NAMES):
        assert f"`{name}`" in PRIVACY, f"{name} is not on the privacy page"
    for text in ("lisa report --out", "lisa safety-plan", "lisa remind --install"):
        assert f"| `{text}" in PRIVACY, f"no table row for {text}"
    for text in ("lisa remind --off", "lisa safety-plan delete"):
        assert text in PRIVACY.split("## Delete everything")[1]


def test_delete_removes_everything_lisa_wrote(isolated_data_dir, fast_kdf):
    _everything(isolated_data_dir)
    assert vault.delete_vault(isolated_data_dir) is True
    assert not isolated_data_dir.exists()


def test_delete_with_only_a_leftover_temp_file_and_missing_files(tmp_path):
    d = tmp_path / "lisa"
    d.mkdir()
    (d / ".history.lisa.zz.tmp").write_bytes(b"x")
    assert vault.delete_vault(d) is True
    assert not d.exists()
    assert vault.delete_vault(tmp_path / "absent") is False


def test_delete_leaves_other_files_and_the_parent(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    _everything(d)
    (d / "notes.txt").write_text("mine")
    vault.delete_vault(d)
    assert [p.name for p in d.iterdir()] == ["notes.txt"]
    assert tmp_path.exists()


# --- links ----------------------------------------------------------------------------


@symlinks
def test_symlinked_temp_file_is_unlinked_not_followed(tmp_path, fast_kdf):
    outside = tmp_path / "precious.txt"
    outside.write_text("keep me")
    d = tmp_path / "lisa"
    _everything(d)
    (d / ".history.lisa.link.tmp").symlink_to(outside)
    vault.delete_vault(d)
    assert outside.read_text() == "keep me"
    assert not d.exists()


@symlinks
def test_dangling_symlink_is_removed(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    _everything(d)
    (d / ".history.lisa.dead.tmp").symlink_to(tmp_path / "nowhere")
    vault.delete_vault(d)
    assert not d.exists()


def test_hard_linked_temp_file_does_not_damage_the_other_name(tmp_path, fast_kdf):
    outside = tmp_path / "precious.txt"
    outside.write_text("keep me")
    d = tmp_path / "lisa"
    _everything(d)
    os.link(outside, d / ".history.lisa.hard.tmp")
    vault.delete_vault(d)
    assert outside.read_text() == "keep me"
    assert not d.exists()


@symlinks
def test_symlinked_data_folder_is_refused(tmp_path, fast_kdf):
    real = tmp_path / "real"
    _everything(real)
    link = tmp_path / "lisa"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(vault.VaultError):
        vault.delete_vault(link)
    assert (real / "history.lisa").exists()


def test_a_directory_with_a_temp_name_is_refused_not_deleted(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    _everything(d)
    (d / ".history.lisa.dir.tmp").mkdir()
    (d / ".history.lisa.dir.tmp" / "inner").write_text("x")
    with pytest.raises(vault.VaultError):
        vault.delete_vault(d)
    assert (d / ".history.lisa.dir.tmp" / "inner").exists()


# --- reminders ------------------------------------------------------------------------


@pytest.fixture
def homes(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    return home


def _install_reminder(homes):
    d = remind.systemd_dir()
    d.mkdir(parents=True)
    (d / "lisa-checkin.timer").write_text("t")
    (d / "lisa-checkin.service").write_text("s")


def test_no_reminder_means_no_note(homes):
    assert remind.installed_files() == [] and remind.leftover_note() is None


def test_reminder_files_are_found_and_not_removed_by_history_delete(
    homes, isolated_data_dir, fast_kdf, capsys
):
    _install_reminder(homes)
    _everything(isolated_data_dir)
    assert cli.main(["history", "delete", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "lisa remind --off" in out and "lisa-checkin.timer" in out
    assert (remind.systemd_dir() / "lisa-checkin.timer").exists()  # the data-free reminder stays


def test_note_also_shown_when_there_was_no_history(homes, isolated_data_dir, capsys):
    _install_reminder(homes)
    assert cli.main(["history", "delete", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "No saved history" in out and "lisa remind --off" in out


def test_no_note_without_a_reminder(homes, isolated_data_dir, fast_kdf, capsys):
    _everything(isolated_data_dir)
    assert cli.main(["history", "delete", "--yes"]) == 0
    assert "remind" not in capsys.readouterr().out


def test_safety_plan_delete_is_covered_by_history_delete(isolated_data_dir, fast_kdf):
    Vault.create(PASS, isolated_data_dir).set_safety_plan({"warning_signs": ["a"]})
    # the plan lives in history.lisa, so one delete removes both
    vault.delete_vault(isolated_data_dir)
    assert not Vault.exists(isolated_data_dir)
