"""Issue #81: every file Lisa writes is listed on the privacy page and removed by delete."""

import contextlib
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


def test_files_left_by_the_real_writers_are_owned_and_listed(isolated_data_dir, fast_kdf):
    seen: set[str] = set()
    history = Vault.create(PASS, isolated_data_dir)
    seen |= {p.name for p in isolated_data_dir.iterdir()}
    history.add(_result())
    seen |= {p.name for p in isolated_data_dir.iterdir()}
    history.set_safety_plan({"warning_signs": ["a"]})
    seen |= {p.name for p in isolated_data_dir.iterdir()}
    history.change_passphrase("another long passphrase")
    seen |= {p.name for p in isolated_data_dir.iterdir()}
    history.clear_safety_plan()
    seen |= {p.name for p in isolated_data_dir.iterdir()}
    assert "history.lisa" in seen and vault.LOCK_NAME in seen, "the writers did not run"
    assert all(vault.is_owned_name(name) for name in seen), seen
    on_disk = {p.name for p in isolated_data_dir.iterdir()}
    assert on_disk == {p.name for p in vault.owned_files(isolated_data_dir)}


def test_hand_made_leftovers_are_all_listed(isolated_data_dir, fast_kdf):
    _everything(isolated_data_dir)
    on_disk = {p.name for p in isolated_data_dir.iterdir()}
    assert on_disk == {p.name for p in vault.owned_files(isolated_data_dir)}


def test_privacy_page_lists_every_owned_name_and_reminder_file():
    for name in (*vault.OWNED_FILE_NAMES, *remind.REMINDER_FILE_NAMES):
        assert f"`{name}`" in PRIVACY, f"{name} is not on the privacy page"
    for pattern in vault.OWNED_TEMP_PATTERNS:
        assert f"`{pattern}`" in PRIVACY, pattern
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


@pytest.mark.parametrize("name", ["history.lisa", "history.mcv"])
def test_hard_linked_history_is_overwritten_not_just_unlinked(tmp_path, fast_kdf, name):
    d = tmp_path / "lisa"
    d.mkdir()
    (d / name).write_bytes(b"SECRETDATA")
    os.link(d / name, tmp_path / "backup")
    assert vault.delete_vault(d) is True
    assert b"SECRETDATA" not in (tmp_path / "backup").read_bytes()
    assert not d.exists()


@pytest.mark.parametrize("odd", ["tmp-dir", "tmp-fifo", "lock-dir", "lock-symlink"])
def test_a_stray_entry_never_keeps_the_history_alive(tmp_path, fast_kdf, odd):
    d = tmp_path / "lisa"
    _everything(d)
    (d / vault.LOCK_NAME).unlink()
    if odd == "tmp-dir":
        (d / ".history.lisa.dir.tmp").mkdir()
    elif odd == "tmp-fifo":
        os.mkfifo(d / ".history.lisa.fifo.tmp")
    elif odd == "lock-dir":
        (d / vault.LOCK_NAME).mkdir()
    else:
        (d / vault.LOCK_NAME).symlink_to(tmp_path / "elsewhere")
    with pytest.raises(vault.VaultError, match="history was deleted"):
        vault.delete_vault(d)
    assert not (d / "history.lisa").exists() and not (d / "history.mcv").exists()
    assert not list(d.glob(".history.*.tmp")) or odd.startswith("tmp")


@symlinks
def test_symlinked_data_folder_is_refused(tmp_path, fast_kdf):
    real = tmp_path / "real"
    _everything(real)
    link = tmp_path / "lisa"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(vault.VaultError):
        vault.delete_vault(link)
    assert (real / "history.lisa").exists()


def test_a_directory_with_a_temp_name_is_left_alone(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    _everything(d)
    (d / ".history.lisa.dir.tmp").mkdir()
    (d / ".history.lisa.dir.tmp" / "inner").write_text("x")
    with pytest.raises(vault.VaultError):
        vault.delete_vault(d)
    assert (d / ".history.lisa.dir.tmp" / "inner").exists()


@pytest.fixture
def both_folders(tmp_path, monkeypatch):
    """The platform default location with a ``lisa`` and an old ``moodcheck`` folder."""
    monkeypatch.delenv("LISA_DATA_DIR", raising=False)
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    (tmp_path / "lisa").mkdir(mode=0o700)
    (tmp_path / "lisa" / "history.lisa").write_bytes(b"x")
    (tmp_path / "moodcheck").mkdir(mode=0o700)
    (tmp_path / "moodcheck" / "history.mcv").write_bytes(b"y")
    return tmp_path


def test_old_moodcheck_history_is_deleted_too_and_does_not_come_back(both_folders):
    """Issue #92: after delete there is no history left to fall back to."""
    assert vault.delete_vault() is True
    assert not (both_folders / "moodcheck" / "history.mcv").exists()
    assert not (both_folders / "lisa" / "history.lisa").exists()
    assert not Vault.exists(vault.default_data_dir())
    assert vault.delete_vault() is False


def test_old_folder_temp_copies_and_lock_are_removed_and_other_files_kept(both_folders):
    old = both_folders / "moodcheck"
    (old / ".history.mcv.abc.tmp").write_bytes(b"z")
    (old / vault.LOCK_NAME).write_bytes(b"")
    (old / "notes.txt").write_text("mine")
    vault.delete_vault()
    assert sorted(p.name for p in old.iterdir()) == ["notes.txt"]


def test_delete_works_when_only_the_old_folder_has_a_history(both_folders):
    (both_folders / "lisa" / "history.lisa").unlink()
    assert vault.default_data_dir() == both_folders / "moodcheck"
    assert vault.delete_vault() is True
    assert not (both_folders / "moodcheck").exists()
    assert (both_folders / "lisa").is_dir()


def test_old_folder_is_left_alone_when_the_location_is_chosen(both_folders, monkeypatch):
    chosen = both_folders / "chosen" / "lisa"
    chosen.mkdir(parents=True, mode=0o700)
    (chosen / "history.lisa").write_bytes(b"x")
    monkeypatch.setenv("LISA_DATA_DIR", str(chosen))
    assert vault.delete_vault() is True
    assert (both_folders / "moodcheck" / "history.mcv").exists()
    assert (both_folders / "lisa" / "history.lisa").exists()


def test_old_folder_is_left_alone_when_a_directory_is_passed(both_folders):
    assert vault.delete_vault(both_folders / "lisa") is True
    assert (both_folders / "moodcheck" / "history.mcv").exists()


@symlinks
def test_a_linked_old_folder_is_not_followed_and_lisa_is_still_deleted(both_folders):
    real = both_folders / "elsewhere"
    real.mkdir()
    (both_folders / "moodcheck" / "history.mcv").unlink()
    (both_folders / "moodcheck").rmdir()
    (both_folders / "moodcheck").symlink_to(real, target_is_directory=True)
    (real / "history.mcv").write_bytes(b"y")
    assert vault.delete_vault() is True
    assert not (both_folders / "lisa" / "history.lisa").exists()
    assert (real / "history.mcv").exists()


@symlinks
def test_cli_does_not_say_deleted_while_a_linked_old_folder_still_holds_a_history(
    both_folders, capsys
):
    real = both_folders / "elsewhere"
    real.mkdir()
    (both_folders / "moodcheck" / "history.mcv").unlink()
    (both_folders / "moodcheck").rmdir()
    (both_folders / "moodcheck").symlink_to(real, target_is_directory=True)
    (real / "history.mcv").write_bytes(b"y")
    code, out = _delete_via_cli(True)
    err = capsys.readouterr().err
    assert code == 1 and "Deleted." not in out
    assert "NOT everything was deleted" in err
    assert str(both_folders / "moodcheck" / "history.mcv") in err
    assert not (both_folders / "lisa" / "history.lisa").exists()
    assert (real / "history.mcv").read_bytes() == b"y"  # never followed


@symlinks
def test_a_refused_live_folder_still_deletes_the_old_one(both_folders):
    (both_folders / "lisa" / "history.lisa").unlink()
    (both_folders / "lisa").rmdir()
    real = both_folders / "real"
    real.mkdir()
    (real / "history.lisa").write_bytes(b"x")
    (both_folders / "lisa").symlink_to(real, target_is_directory=True)
    with pytest.raises(vault.VaultError):
        vault.delete_vault()
    assert not (both_folders / "moodcheck" / "history.mcv").exists()
    assert (real / "history.lisa").exists()  # the linked folder is refused, not followed


def test_cli_delete_leaves_no_history_to_fall_back_to(both_folders):
    assert cli.main(["history", "delete", "--yes"]) == 0
    assert not (both_folders / "moodcheck" / "history.mcv").exists()
    assert not Vault.exists(vault.default_data_dir())


def test_cli_delete_prompt_names_the_old_folder(both_folders, capsys):
    from lisa_companion import history

    lines: list[str] = []
    history.cmd_delete(False, read=lambda _: "DELETE", write=lines.append)
    assert any(str(both_folders / "moodcheck") in line for line in lines)
    assert not (both_folders / "moodcheck" / "history.mcv").exists()


def _delete_via_cli(yes, typed="DELETE"):
    from lisa_companion import history

    lines: list[str] = []
    code = history.cmd_delete(yes, read=lambda _: typed, write=lines.append)
    return code, "\n".join(lines)


def test_live_has_no_history_but_old_folder_has_a_real_one(both_folders):
    """The folder in use is empty; the old folder holds a history file under a Lisa name."""
    (both_folders / "lisa" / "history.lisa").unlink()
    (both_folders / "moodcheck" / "history.mcv").unlink()
    (both_folders / "moodcheck" / "history.lisa").write_bytes(b"y")
    assert vault.default_data_dir() == both_folders / "lisa"
    assert not Vault.exists(both_folders / "lisa")
    for yes in (True, False):
        (both_folders / "moodcheck").mkdir(exist_ok=True, mode=0o700)  # delete removes it
        (both_folders / "moodcheck" / "history.lisa").write_bytes(b"y")
        code, out = _delete_via_cli(yes)
        assert code == 0
        assert not (both_folders / "moodcheck" / "history.lisa").exists()
        assert "No saved history" not in out
        assert "Deleted" in out and str(both_folders / "moodcheck") in out
        if not yes:
            assert "permanently deletes" in out


def test_live_empty_and_old_folder_with_only_temp_copies(both_folders):
    (both_folders / "lisa" / "history.lisa").unlink()
    (both_folders / "moodcheck" / "history.mcv").unlink()
    for yes in (True, False):
        (both_folders / "moodcheck").mkdir(exist_ok=True, mode=0o700)
        tmp = both_folders / "moodcheck" / ".history.mcv.abc.tmp"
        tmp.write_bytes(b"z")
        code, out = _delete_via_cli(yes)
        assert code == 0 and not tmp.exists()
        assert "No saved history" not in out and "Deleted" in out
        assert str(both_folders / "moodcheck") in out


def test_nothing_anywhere_still_says_no_saved_history(both_folders):
    (both_folders / "lisa" / "history.lisa").unlink()
    (both_folders / "moodcheck" / "history.mcv").unlink()
    (both_folders / "moodcheck" / vault.LOCK_NAME).write_bytes(b"")  # a lock alone is not history
    code, out = _delete_via_cli(True)
    assert code == 0 and "No saved history to delete." in out


def test_declining_the_prompt_keeps_the_old_folder(both_folders):
    (both_folders / "lisa" / "history.lisa").unlink()
    (both_folders / "moodcheck" / "history.mcv").unlink()
    (both_folders / "moodcheck" / ".history.mcv.abc.tmp").write_bytes(b"z")
    code, out = _delete_via_cli(False, typed="no")
    assert code == 1 and "Not deleted." in out
    assert (both_folders / "moodcheck" / ".history.mcv.abc.tmp").exists()


# --- failures in one folder (breaker findings on #116) --------------------------------------

posix_only = pytest.mark.skipif(
    os.name != "posix" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs permission bits and a non-root user",
)


@pytest.fixture
def restore_modes(both_folders):
    yield
    for name in ("lisa", "moodcheck"):
        folder = both_folders / name
        if folder.exists():
            folder.chmod(0o700)


@posix_only
def test_unreadable_old_folder_does_not_crash_the_choice_of_folder(both_folders, restore_modes):
    """On Python 3.10 to 3.13 ``Path.exists`` raises PermissionError inside an unreadable
    folder; choosing the data folder must not crash on the old one, with or without a
    history in ``lisa``."""
    (both_folders / "moodcheck").chmod(0)
    assert vault.default_data_dir() == both_folders / "lisa"
    (both_folders / "lisa" / "history.lisa").unlink()
    assert vault.default_data_dir() == both_folders / "lisa"
    assert vault.other_default_dir() == both_folders / "moodcheck"


@posix_only
@pytest.mark.parametrize("mode", [0, 0o600])
def test_unreadable_lisa_folder_is_an_error_not_a_quiet_switch_to_the_old_history(
    both_folders, restore_modes, capsys, mode
):
    """Lisa cannot tell whether ``lisa`` holds the history, so it must not show, add to or
    delete the old moodcheck one instead without a word."""
    (both_folders / "lisa").chmod(mode)
    with pytest.raises(vault.VaultLocationError) as info:
        vault.default_data_dir()
    assert str(both_folders / "lisa") in str(info.value) and "permissions" in str(info.value)
    with pytest.raises(vault.VaultError):
        Vault.exists()
    with pytest.raises(vault.VaultError):
        vault.delete_vault()
    code, _ = _delete_via_cli(True)
    assert code == 1 and str(both_folders / "lisa") in capsys.readouterr().err
    assert (both_folders / "moodcheck" / "history.mcv").read_bytes() == b"y"  # nothing touched
    (both_folders / "lisa").chmod(0o700)
    assert (both_folders / "lisa" / "history.lisa").read_bytes() == b"x"


def test_a_missing_lisa_folder_still_falls_back_to_the_old_history(both_folders):
    (both_folders / "lisa" / "history.lisa").unlink()
    assert vault.default_data_dir() == both_folders / "moodcheck"
    (both_folders / "lisa").rmdir()
    assert vault.default_data_dir() == both_folders / "moodcheck"


@posix_only
def test_unreadable_old_folder_does_not_block_deleting_the_live_history(
    both_folders, restore_modes, capsys
):
    (both_folders / "moodcheck").chmod(0)
    code, out = _delete_via_cli(True)
    err = capsys.readouterr().err
    assert not (both_folders / "lisa" / "history.lisa").exists()
    assert code == 1
    assert str(both_folders / "moodcheck") in err + out


@posix_only
def test_unreadable_old_folder_with_the_prompt(both_folders, restore_modes, capsys):
    (both_folders / "moodcheck").chmod(0)
    code, out = _delete_via_cli(False)
    assert code == 1
    assert not (both_folders / "lisa" / "history.lisa").exists()
    assert str(both_folders / "moodcheck") in out + capsys.readouterr().err


@posix_only
def test_a_history_still_there_outranks_a_partial_leftover(both_folders, restore_modes):
    (both_folders / "lisa" / vault.LOCK_NAME).mkdir()  # live: history goes, odd .lock stays
    (both_folders / "moodcheck").chmod(0o500)  # old: history.mcv cannot be unlinked
    with pytest.raises(vault.VaultError) as caught:
        vault.delete_vault()
    assert not isinstance(caught.value, vault.PartialDeleteError)
    message = str(caught.value)
    assert str(both_folders / "moodcheck") in message
    assert str(both_folders / "lisa") in message
    assert (both_folders / "moodcheck" / "history.mcv").exists()


@posix_only
def test_a_failure_names_the_folder_and_says_the_other_was_cleaned(both_folders, restore_modes):
    (both_folders / "lisa").chmod(0o500)  # live cannot be written; old is fine
    with pytest.raises(vault.VaultError) as caught:
        vault.delete_vault()
    message = str(caught.value)
    assert str(both_folders / "lisa") in message
    assert str(both_folders / "moodcheck") in message and "cleaned" in message
    assert not (both_folders / "moodcheck" / "history.mcv").exists()


def test_live_folder_with_only_a_temp_copy_is_cleaned(both_folders):
    (both_folders / "lisa" / "history.lisa").unlink()
    (both_folders / "moodcheck" / "history.mcv").unlink()
    (both_folders / "moodcheck").rmdir()
    tmp = both_folders / "lisa" / ".history.lisa.abc.tmp"
    for yes in (True, False):
        tmp.write_bytes(b"z")
        code, out = _delete_via_cli(yes)
        assert code == 0 and not tmp.exists()
        assert "No saved history" not in out
        (both_folders / "lisa").mkdir(exist_ok=True, mode=0o700)


@posix_only
def test_unreadable_empty_old_folder_is_reported_as_not_checked(both_folders, restore_modes):
    (both_folders / "moodcheck" / "history.mcv").unlink()
    (both_folders / "moodcheck").chmod(0)
    with pytest.raises(vault.VaultError) as caught:
        vault.delete_vault()
    message = str(caught.value)
    assert not (both_folders / "lisa" / "history.lisa").exists()
    assert "could not be read" in message and "not checked" in message
    assert "older Lisa history" in message
    assert "cannot delete the history file" not in message
    assert str(both_folders / "moodcheck") in message


@posix_only
def test_cleaned_lists_only_folders_where_something_was_deleted(both_folders, restore_modes):
    (both_folders / "lisa" / "history.lisa").unlink()
    (both_folders / "lisa").rmdir()  # the live folder does not exist at all
    (both_folders / "moodcheck").chmod(0)
    with pytest.raises(vault.VaultError) as caught:
        vault.delete_vault()
    assert str(both_folders / "lisa") not in str(caught.value)
    assert "was cleaned" not in str(caught.value)


@posix_only
def test_cli_still_exits_1_for_an_unreadable_old_folder(both_folders, restore_modes, capsys):
    (both_folders / "moodcheck" / "history.mcv").unlink()
    (both_folders / "moodcheck").chmod(0)
    code, _ = _delete_via_cli(True)
    err = capsys.readouterr().err
    assert code == 1 and "not checked" in err
    assert not (both_folders / "lisa" / "history.lisa").exists()


# --- code-review findings on #116 -----------------------------------------------------------


def test_the_other_folder_is_cleaned_before_the_live_one(both_folders, monkeypatch):
    """A half-done delete must never leave the old history as the only one."""
    order: list[Path] = []
    real = vault._delete_in

    def spy(directory, *args, **kwargs):
        order.append(directory)
        return real(directory, *args, **kwargs)

    monkeypatch.setattr(vault, "_delete_in", spy)
    vault.delete_vault()
    assert order == [both_folders / "moodcheck", both_folders / "lisa"]


@posix_only
def test_a_live_failure_does_not_claim_the_live_history_was_deleted(both_folders, restore_modes):
    (both_folders / "lisa").chmod(0o500)  # the live history cannot be removed
    with pytest.raises(vault.MultiFolderError) as caught:
        vault.delete_vault()
    assert caught.value.live_deleted is False
    assert (both_folders / "lisa" / "history.lisa").exists()
    assert not (both_folders / "moodcheck" / "history.mcv").exists()


def test_live_deleted_is_true_when_the_live_history_went(both_folders):
    (both_folders / "moodcheck" / vault.LOCK_NAME).mkdir()  # the other folder keeps an odd entry
    with pytest.raises(vault.VaultError):
        vault.delete_vault()
    assert not (both_folders / "lisa" / "history.lisa").exists()


def test_cli_prints_no_delete_note_when_the_live_history_is_still_there(both_folders, monkeypatch):
    def boom(directory=None, **kwargs):
        raise vault.MultiFolderError("the live one failed", live_deleted=False)

    monkeypatch.setattr(vault, "delete_vault", boom)
    code, out = _delete_via_cli(True)
    assert code == 1 and vault.DELETE_NOTE not in out


def _proven(*names):
    """The ``old_history`` argument for files as they are now: ``{name: fingerprint}``."""
    old = Path(vault.other_default_dir() or "")
    return {n: vault.file_fingerprint(old / n) for n in names}


def test_old_history_not_proven_is_kept_but_temp_and_lock_files_go(both_folders):
    old = both_folders / "moodcheck"
    (old / ".history.mcv.abc.tmp").write_bytes(b"z")
    (old / vault.LOCK_NAME).write_bytes(b"")
    assert vault.delete_vault(old_history={}) is True
    assert not (both_folders / "lisa" / "history.lisa").exists()
    assert sorted(p.name for p in old.iterdir()) == ["history.mcv"]


def test_an_empty_proven_list_deletes_no_old_history_file(both_folders):
    old = both_folders / "moodcheck"
    (old / "history.lisa").write_bytes(b"second")
    vault.delete_vault(old_history={})
    assert sorted(p.name for p in old.iterdir()) == ["history.lisa", "history.mcv"]


@pytest.mark.parametrize("proven", ["history.lisa", "history.mcv"])
def test_only_the_proven_old_history_file_is_deleted(both_folders, proven):
    old = both_folders / "moodcheck"
    (old / "history.lisa").write_bytes(b"second")
    assert vault.delete_vault(old_history=_proven(proven)) is True
    other = ({"history.lisa", "history.mcv"} - {proven}).pop()
    assert sorted(p.name for p in old.iterdir()) == [other]


def test_a_file_that_is_not_on_the_proven_list_is_not_deleted(both_folders):
    old = both_folders / "moodcheck"
    (old / "history.lisa").write_bytes(b"appeared after the proof")
    proof = _proven("history.mcv")
    assert vault.delete_vault(old_history=proof) is True
    assert [p.name for p in old.iterdir()] == ["history.lisa"]
    assert (old / "history.lisa").read_bytes() == b"appeared after the proof"


def test_a_file_swapped_after_the_proof_is_not_deleted(both_folders):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    (old / "history.mcv").write_bytes(b"someone else's history")
    vault.delete_vault(old_history=proof)
    assert (old / "history.mcv").read_bytes() == b"someone else's history"


def test_a_file_swapped_while_the_delete_runs_is_not_deleted(both_folders, monkeypatch):
    """The fingerprint is checked again once the folder is locked, right before the wipe."""
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    real = vault._locked

    def swap_after_the_first_check(directory):
        if directory == old:
            (old / "history.mcv").write_bytes(b"swapped in")
        return real(directory)

    monkeypatch.setattr(vault, "_locked", swap_after_the_first_check)
    vault.delete_vault(old_history=proof)
    assert (old / "history.mcv").read_bytes() == b"swapped in"


def test_a_replaced_file_that_cannot_be_read_is_not_proven(both_folders, monkeypatch):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    monkeypatch.setattr(vault, "file_fingerprint", lambda path: None)
    vault.delete_vault(old_history=proof)
    assert (old / "history.mcv").exists()


def test_a_replacement_over_the_size_limit_is_not_proven(both_folders, monkeypatch):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    (old / "history.mcv").write_bytes(b"x" * 64)
    monkeypatch.setattr(vault, "MAX_FILE_BYTES", 8, raising=False)
    vault.delete_vault(old_history=proof)
    assert (old / "history.mcv").exists()


def test_a_path_traversal_name_deletes_nothing_outside_the_old_folder(both_folders):
    outside = both_folders / "precious.txt"
    outside.write_bytes(b"keep me")
    old = both_folders / "moodcheck"
    fp = vault.file_fingerprint(old / "history.mcv")
    traversal = {"../precious.txt": "0" * 64, "../lisa/history.lisa": fp, "/etc/passwd": fp}
    vault.delete_vault(old_history=traversal)
    assert outside.read_bytes() == b"keep me"
    assert (old / "history.mcv").exists()  # not named, so not deleted


@symlinks
def test_a_linked_old_history_is_never_followed_or_deleted(both_folders):
    old = both_folders / "moodcheck"
    target = both_folders / "target.bin"
    target.write_bytes(b"not lisa's")
    (old / "history.lisa").symlink_to(target)
    fp = vault.file_fingerprint(old / "history.mcv")
    assert vault.delete_vault(old_history={"history.mcv": fp, "history.lisa": fp}) is True
    assert target.read_bytes() == b"not lisa's"
    assert (old / "history.lisa").is_symlink()  # named in the list, still never touched
    assert not (old / "history.mcv").exists()


@symlinks
def test_a_file_swapped_for_a_link_after_the_proof_is_not_deleted(both_folders):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    target = both_folders / "target.bin"
    target.write_bytes(b"not lisa's")
    (old / "history.mcv").unlink()
    (old / "history.mcv").symlink_to(target)
    vault.delete_vault(old_history=proof)
    assert target.read_bytes() == b"not lisa's"
    assert (old / "history.mcv").is_symlink()


def test_a_file_swapped_after_the_proof_check_but_before_the_wipe_is_kept(
    both_folders, monkeypatch
):
    """The swap happens after the hash was taken from the open file, right before the unlink."""
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    real = vault._still_the_file

    def swap_then_compare(path, info, *args):
        if path.parent == old:
            path.unlink()
            path.write_bytes(b"swapped in after the proof")
        return real(path, info, *args)

    monkeypatch.setattr(vault, "_still_the_file", swap_then_compare)
    report = vault.DeleteReport()
    vault.delete_vault(old_history=proof, report=report)
    assert (old / "history.mcv").read_bytes() == b"swapped in after the proof"
    assert old / "history.mcv" in report.kept and old / "history.mcv" not in report.removed


def test_the_report_names_what_was_deleted_and_what_the_recheck_kept(both_folders, monkeypatch):
    old = both_folders / "moodcheck"
    (old / "history.lisa").write_bytes(b"second")
    proof = _proven("history.lisa", "history.mcv")
    real = vault._locked

    def swap_inside_the_lock(directory):
        if directory == old:
            (old / "history.mcv").write_bytes(b"changed after the proof")
        return real(directory)

    monkeypatch.setattr(vault, "_locked", swap_inside_the_lock)
    report = vault.DeleteReport()
    assert vault.delete_vault(old_history=proof, report=report) is True
    assert old / "history.lisa" in report.removed
    assert report.kept == [old / "history.mcv"]
    assert (old / "history.mcv").exists() and not (old / "history.lisa").exists()


def test_an_old_file_the_proof_does_not_match_is_reported_kept_not_deleted(both_folders):
    old = both_folders / "moodcheck"
    report = vault.DeleteReport()
    assert vault.delete_vault(old_history={"history.mcv": "0" * 64}, report=report) is True
    assert report.removed == [both_folders / "lisa" / "history.lisa"]
    assert report.kept == [old / "history.mcv"]
    assert (old / "history.mcv").exists()


@symlinks
def test_an_odd_lock_entry_recheck_catches_a_swap_after_the_first_check(both_folders, monkeypatch):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    target = both_folders / "lock-target"
    target.write_bytes(b"")
    (old / vault.LOCK_NAME).symlink_to(target)
    real = vault._delete_owned

    def swap_first(present, stale, problems, **kw):
        if present and present[0].parent == old:
            (old / "history.mcv").write_bytes(b"swapped in")
        return real(present, stale, problems, **kw)

    monkeypatch.setattr(vault, "_delete_owned", swap_first)
    with contextlib.suppress(vault.VaultError):
        vault.delete_vault(old_history=proof)
    assert (old / "history.mcv").read_bytes() == b"swapped in"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs fifos")
@pytest.mark.parametrize("proven", [True, False])
def test_a_fifo_in_place_of_the_history_does_not_hang_and_is_kept(both_folders, proven):
    import subprocess
    import sys
    import textwrap

    old = both_folders / "moodcheck"
    (old / "history.mcv").unlink()
    os.mkfifo(old / "history.mcv")
    code = textwrap.dedent(
        f"""
        from lisa_companion import vault
        try:
            vault.delete_vault(old_history={{"history.mcv": "0" * 64}} if {proven} else None)
        except vault.VaultError:
            pass
        """
    )
    env = {**os.environ, "XDG_DATA_HOME": str(both_folders)}
    run = subprocess.run([sys.executable, "-c", code], env=env, timeout=2, check=False)
    assert run.returncode == 0
    import stat

    assert stat.S_ISFIFO((old / "history.mcv").lstat().st_mode)


@pytest.mark.skipif(not hasattr(os, "link"), reason="needs hard links")
def test_a_proven_file_with_another_hard_link_is_kept_and_the_other_name_is_untouched(
    both_folders,
):
    old = both_folders / "moodcheck"
    outside = both_folders / "outside-copy"
    os.link(old / "history.mcv", outside)
    before = outside.read_bytes()
    proof = _proven("history.mcv")
    report = vault.DeleteReport()
    vault.delete_vault(old_history=proof, report=report)
    assert outside.read_bytes() == before
    assert (old / "history.mcv").read_bytes() == before
    assert report.kept == [old / "history.mcv"]


def test_with_no_list_given_both_folders_are_emptied_as_before(both_folders):
    assert vault.delete_vault() is True
    assert not (both_folders / "moodcheck" / "history.mcv").exists()


def test_a_proven_list_never_applies_to_the_folder_in_use(both_folders):
    assert vault.delete_vault(old_history={}) is True
    assert not (both_folders / "lisa" / "history.lisa").exists()
    assert (both_folders / "moodcheck" / "history.mcv").exists()


def test_passphrase_proof_checks_the_named_file_only(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    Vault.create(PASS, d, fast_kdf).add(_result())
    Vault.create("another long passphrase", tmp_path / "b", fast_kdf).add(_result())
    (tmp_path / "b" / "history.lisa").rename(d / "history.mcv")
    assert vault.history_files(d) == [d / "history.lisa", d / "history.mcv"]
    proof = vault.passphrase_proof(d / "history.lisa", PASS)
    assert proof == vault.file_fingerprint(d / "history.lisa")
    assert PASS not in proof and len(proof) == 64
    with pytest.raises(vault.WrongPassphraseError):
        vault.passphrase_proof(d / "history.mcv", PASS)
    assert vault.passphrase_proof(d / "history.mcv", "another long passphrase")
    Vault.open(PASS, d).add(_result())  # the file changed: the old proof no longer matches
    assert vault.file_fingerprint(d / "history.lisa") != proof
    assert vault.file_fingerprint(d / "nothing") is None


def test_check_history_file_tells_a_bad_folder_from_a_bad_file(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    Vault.create(PASS, d, fast_kdf)
    vault.check_history_file(d / "history.lisa")
    (d / "history.mcv").write_bytes(b"not a history")
    with pytest.raises(vault.VaultCorruptError):
        vault.check_history_file(d / "history.mcv")
    if os.name == "posix":
        d.chmod(0o755)
        with pytest.raises(vault.VaultLocationError, match="chmod 700"):
            vault.check_history_file(d / "history.lisa")
        with pytest.raises(vault.VaultLocationError, match="chmod 700"):
            vault.passphrase_proof(d / "history.lisa", PASS)


# Windows cannot run here: its ``lstat`` results are simulated.
_REPARSE = 0x400
_JUNCTION, _SYMLINK, _CLOUD = 0xA0000003, 0xA000000C, 0x9000001A


def _winstat(attributes, tag=None):
    from types import SimpleNamespace

    info = SimpleNamespace(st_mode=0o040700, st_file_attributes=attributes)
    if tag is not None:
        info.st_reparse_tag = tag
    return info


@pytest.mark.parametrize(
    ("info", "link"),
    [
        (_winstat(0x10, 0), False),  # a plain directory
        (_winstat(0x10 | _REPARSE, _JUNCTION), True),
        (_winstat(0x10 | _REPARSE, _SYMLINK), True),
        (_winstat(0x10 | _REPARSE, _CLOUD), False),  # a synced folder is not a link
        (_winstat(0x10 | _REPARSE), True),  # tag unknown: the safe side
        (_winstat(0x10, _JUNCTION), False),  # a stale tag without the attribute
    ],
)
def test_windows_reparse_data_decides_what_is_a_link(info, link):
    assert vault._is_reparse_link(info) is link


def _old_windows(monkeypatch, stats):
    """Pretend to be Windows on Python 3.10/3.11: no ``Path.is_junction``, and ``os.lstat``
    answers from ``stats`` for the paths named there."""
    real = os.lstat
    # 3.13 defines it on a base class of Path, so remove it wherever the MRO has it.
    for cls in type(Path()).__mro__:
        if "is_junction" in vars(cls):
            monkeypatch.delattr(cls, "is_junction")
    monkeypatch.setattr(vault.sys, "platform", "win32")
    monkeypatch.setattr(vault.os, "lstat", lambda p, *a, **k: stats.get(str(p)) or real(p, *a, **k))


def test_a_junction_is_found_without_is_junction(both_folders, monkeypatch):
    old = both_folders / "moodcheck"
    _old_windows(monkeypatch, {str(old): _winstat(0x10 | _REPARSE, _JUNCTION)})
    assert not hasattr(Path, "is_junction")
    assert vault._is_link(old) is True
    assert vault._is_link(both_folders / "lisa") is False


def test_a_plain_folder_whose_resolved_name_is_spelled_differently_is_not_a_link(
    both_folders, monkeypatch
):
    """``C:\\Users\\RUNNER~1\\...`` resolves to the long name, and letter case can differ:
    comparing the text of resolved paths called such a folder a link and refused the delete."""
    old = both_folders / "moodcheck"
    _old_windows(monkeypatch, {str(old): _winstat(0x10, 0)})
    real = os.path.realpath
    monkeypatch.setattr(vault.os.path, "realpath", lambda p, *a, **k: real(p, *a, **k).upper())
    assert vault._is_link(old) is False


def test_a_folder_that_cannot_be_examined_is_not_called_a_link(both_folders, monkeypatch):
    def refuse(path, *a, **k):
        raise PermissionError(13, "Access is denied")

    _old_windows(monkeypatch, {})
    monkeypatch.setattr(vault.os, "lstat", refuse)
    # ``Path.is_symlink`` answers first and swallows the error; the fallback must too
    assert vault._is_link(both_folders / "nowhere") is False


@symlinks
def test_remaining_text_for_a_linked_folder_talks_about_the_link_not_a_file(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "history.mcv").write_bytes(b"y")
    link = tmp_path / "moodcheck"
    link.symlink_to(real, target_is_directory=True)
    text = vault.remaining_text(link / "history.mcv")
    assert f"The folder {link} is a link" in text and "Remove that link yourself" in text
    assert "Delete that file yourself" not in text and "delete that file yourself" not in text
    (tmp_path / "lisa").mkdir()
    (tmp_path / "lisa" / "history.mcv").symlink_to(real / "history.mcv")
    text = vault.remaining_text(tmp_path / "lisa" / "history.mcv")
    assert "That file is a symbolic link" in text and "Remove the link yourself" in text
    plain = vault.remaining_text(real / "history.mcv")
    assert "delete that file yourself" in plain and "permissions" in plain
    assert "symbolic link" not in plain and "is a link" not in plain


def test_a_junction_is_not_followed(both_folders, monkeypatch):
    """Windows directory junctions are not symbolic links; ``is_junction`` finds them."""
    bad = {both_folders / "moodcheck"}
    monkeypatch.setattr(Path, "is_junction", lambda self: self in bad, raising=False)
    assert vault.other_default_dir() is None
    bad.add(both_folders / "lisa")
    with pytest.raises(vault.VaultLocationError):
        vault.delete_vault(both_folders / "lisa")
    assert (both_folders / "lisa" / "history.lisa").exists()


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


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores modes")
def test_unreadable_reminder_folder_is_not_a_crash(homes, isolated_data_dir, fast_kdf, capsys):
    _install_reminder(homes)
    _everything(isolated_data_dir)
    remind.systemd_dir().chmod(0)
    try:
        assert remind.leftover_note() is None
        assert cli.main(["history", "delete", "--yes"]) == 0
    finally:
        remind.systemd_dir().chmod(0o700)
    assert "Deleted." in capsys.readouterr().out


def test_partial_delete_is_its_own_error(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    _everything(d)
    (d / ".history.lisa.dir.tmp").mkdir()
    with pytest.raises(vault.PartialDeleteError):
        vault.delete_vault(d)


def test_cli_partial_delete_prints_notes_and_exits_nonzero(
    homes, isolated_data_dir, fast_kdf, capsys
):
    _install_reminder(homes)
    _everything(isolated_data_dir)
    (isolated_data_dir / ".history.lisa.dir.tmp").mkdir()
    assert cli.main(["history", "delete", "--yes"]) == 1
    captured = capsys.readouterr()
    assert "history was deleted" in captured.err
    assert "full-disk encryption" in captured.out and "lisa remind --off" in captured.out
    assert not (isolated_data_dir / "history.lisa").exists()


def test_clear_plan_on_plan_only_vault_unlinks_hard_linked_temp_and_skips_odd(tmp_path, fast_kdf):
    outside = tmp_path / "precious.txt"
    outside.write_text("keep me")
    d = tmp_path / "lisa"
    history = Vault.create(PASS, d)
    history.set_safety_plan({"warning_signs": ["a"]})
    os.link(outside, d / ".history.lisa.hard.tmp")
    os.mkfifo(d / ".history.lisa.fifo.tmp")
    with pytest.raises(vault.PartialDeleteError):
        history.clear_safety_plan()
    assert outside.read_text() == "keep me"
    assert not (d / "history.lisa").exists()


def test_clear_plan_leaves_another_history_file_untouched(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    other = tmp_path / "other"
    old = Vault.create(PASS, other)
    old.add(_result())
    history = Vault.create(PASS, d)  # history.lisa holding only a plan
    (d / "history.mcv").write_bytes((other / "history.lisa").read_bytes())  # a real history
    kept = (d / "history.mcv").read_bytes()
    history.set_safety_plan({"warning_signs": ["a"]})
    history.clear_safety_plan()  # no false "still there" error
    assert not (d / "history.lisa").exists()
    assert (d / "history.mcv").read_bytes() == kept
    assert history.safety_plan() is None


def test_still_there_error_names_the_reason(tmp_path, fast_kdf):
    d = tmp_path / "lisa"
    Vault.create(PASS, d).add(_result())
    (d / "history.mcv").mkdir()
    with pytest.raises(vault.VaultError, match="not a regular file"):
        vault.delete_vault(d)


def test_swap_between_stat_and_open_is_refused(tmp_path, monkeypatch):
    outside = tmp_path / "precious.txt"
    outside.write_text("keep me")
    victim = tmp_path / "history.lisa"
    victim.write_bytes(b"mine")
    real_open = os.open

    def swapping_open(path, flags, *a, **k):
        if Path(path) == victim:
            victim.unlink()
            os.link(outside, victim)  # now a name for someone else's file
        return real_open(path, flags, *a, **k)

    monkeypatch.setattr(vault.os, "open", swapping_open)
    with pytest.raises(vault.VaultError, match="changed while deleting"):
        vault._wipe_and_unlink(victim)
    assert outside.read_text() == "keep me"


# --- round 2 of the review of #120 -------------------------------------------------------

import errno  # noqa: E402
import hashlib  # noqa: E402


def _handle_path(monkeypatch):
    """Let the early filter pass everything, so only the checks on the open handle remain."""
    monkeypatch.setattr(vault, "_not_proven", lambda *a, **k: set())


def _proof(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@symlinks
def test_a_folder_swapped_for_a_link_just_before_the_wipe_is_not_followed(
    both_folders, monkeypatch
):
    """The breaker's scenario: the folder passes every check, then becomes a link to a place
    with a file of the same bytes right before the wipe."""
    old = both_folders / "moodcheck"
    outside = both_folders / "outside"
    outside.mkdir(mode=0o700)
    (outside / "history.mcv").write_bytes(b"y")  # same bytes: same fingerprint
    proof = _proven("history.mcv")
    real = vault._wipe_proven

    def swap_then_wipe(path, fingerprint, *args):
        if path.parent == old:
            os.rename(old, both_folders / "moved")
            os.symlink(outside, old)
        return real(path, fingerprint, *args)

    monkeypatch.setattr(vault, "_wipe_proven", swap_then_wipe)
    with contextlib.suppress(vault.VaultError):
        vault.delete_vault(old_history=proof)
    assert (outside / "history.mcv").read_bytes() == b"y"


@symlinks
def test_a_folder_swapped_for_a_link_after_it_was_opened_is_not_followed(both_folders, monkeypatch):
    old = both_folders / "moodcheck"
    outside = both_folders / "outside"
    outside.mkdir(mode=0o700)
    (outside / "history.mcv").write_bytes(b"y")
    (outside / ".history.mcv.abc.tmp").write_bytes(b"t")
    (old / ".history.mcv.abc.tmp").write_bytes(b"t")
    proof = _proven("history.mcv")
    real = vault._locked

    def swap_inside(directory):
        if directory == old:
            os.rename(old, both_folders / "moved")
            os.symlink(outside, old)
        return real(directory)

    monkeypatch.setattr(vault, "_locked", swap_inside)
    with contextlib.suppress(vault.VaultError):
        vault.delete_vault(old_history=proof)
    assert (outside / "history.mcv").read_bytes() == b"y"
    assert (outside / ".history.mcv.abc.tmp").read_bytes() == b"t"
    assert not (both_folders / "moved" / "history.mcv").exists()  # the real one went


def test_without_dir_fd_support_the_delete_still_works_by_path(both_folders, monkeypatch):
    monkeypatch.setattr(vault, "_DIR_FD", False)
    old = both_folders / "moodcheck"
    (old / ".history.mcv.abc.tmp").write_bytes(b"t")
    report = vault.DeleteReport()
    assert vault.delete_vault(old_history=_proven("history.mcv"), report=report) is True
    assert not (old / "history.mcv").exists() and not (old / ".history.mcv.abc.tmp").exists()
    assert old / "history.mcv" in report.removed and report.unwiped == []


def _read_only_file_system(monkeypatch, *, unlink_fails):
    """Opening a history file for writing fails with EROFS; optionally so does unlinking it."""
    real_open, real_unlink = os.open, os.unlink

    def no_write(path, flags, *a, **k):
        if flags & (os.O_RDWR | os.O_WRONLY) and "history.mcv" in os.fsdecode(path):
            raise OSError(errno.EROFS, "Read-only file system")
        return real_open(path, flags, *a, **k)

    def no_unlink(path, *a, **k):
        if unlink_fails and "history.mcv" in os.fsdecode(path):
            raise OSError(errno.EROFS, "Read-only file system")
        return real_unlink(path, *a, **k)

    monkeypatch.setattr(os, "open", no_write)
    monkeypatch.setattr(os, "unlink", no_unlink)


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root can write")
def test_a_read_only_history_file_is_removed_and_reported_as_not_wiped(both_folders):
    old = both_folders / "moodcheck"
    (old / "history.mcv").chmod(0o400)
    proof = _proven("history.mcv")
    report = vault.DeleteReport()
    assert vault.delete_vault(old_history=proof, report=report) is True
    assert not (old / "history.mcv").exists()
    assert report.unwiped == [old / "history.mcv"] and old / "history.mcv" in report.removed
    assert report.kept == []


def test_a_file_that_cannot_be_opened_for_writing_is_removed_but_reported_not_wiped(
    both_folders, monkeypatch
):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    _read_only_file_system(monkeypatch, unlink_fails=False)
    report = vault.DeleteReport()
    vault.delete_vault(old_history=proof, report=report)
    assert not (old / "history.mcv").exists()
    assert report.unwiped == [old / "history.mcv"] and report.kept == []


def test_a_read_only_file_system_keeps_the_file_with_the_read_only_reason(
    both_folders, monkeypatch
):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    _read_only_file_system(monkeypatch, unlink_fails=True)
    report = vault.DeleteReport()
    with contextlib.suppress(vault.VaultError):
        vault.delete_vault(old_history=proof, report=report)
    assert (old / "history.mcv").read_bytes() == b"y"
    assert report.kept == [old / "history.mcv"]
    assert report.reasons == {old / "history.mcv": vault.READ_ONLY}


def test_kept_files_carry_the_reason_they_were_kept(both_folders):
    old = both_folders / "moodcheck"
    (old / "history.lisa").write_bytes(b"not listed")
    report = vault.DeleteReport()
    vault.delete_vault(old_history={"history.mcv": "0" * 64}, report=report)
    assert report.reasons == {
        old / "history.mcv": vault.CHANGED,  # listed, but the bytes differ
        old / "history.lisa": vault.NOT_PROVEN,  # not listed
    }


def test_a_swap_between_open_and_the_pre_wipe_check_leaves_the_old_file_unwiped(
    both_folders, monkeypatch
):
    """Guard: the check right before the wipe. Without it the file is overwritten although
    the name no longer points at it."""
    old = both_folders / "moodcheck"
    _handle_path(monkeypatch)
    proof = {"history.mcv": _proof(b"y")}
    real = hashlib.sha256

    def swap_after_hashing(data=b""):
        digest = real(data)
        if data == b"y":
            os.rename(old / "history.mcv", old / "moved")
            (old / "history.mcv").write_bytes(b"someone else's")
        return digest

    monkeypatch.setattr(vault.hashlib, "sha256", swap_after_hashing)
    report = vault.DeleteReport()
    vault.delete_vault(old_history=proof, report=report)
    monkeypatch.setattr(vault.hashlib, "sha256", real)
    assert (old / "moved").read_bytes() == b"y"  # not overwritten
    assert (old / "history.mcv").read_bytes() == b"someone else's"
    assert report.reasons == {old / "history.mcv": vault.CHANGED}


def test_a_swap_after_the_wipe_does_not_unlink_the_new_file(both_folders, monkeypatch):
    """Guard: the check after the wipe. Without it the name is unlinked whatever it is now."""
    old = both_folders / "moodcheck"
    _handle_path(monkeypatch)
    real = os.fsync
    armed = []

    def swap_during_fsync(fd):
        if not armed:
            armed.append(1)
            os.rename(old / "history.mcv", old / "moved")
            (old / "history.mcv").write_bytes(b"someone else's")
        return real(fd)

    monkeypatch.setattr(os, "fsync", swap_during_fsync)
    report = vault.DeleteReport()
    vault.delete_vault(old_history={"history.mcv": _proof(b"y")}, report=report)
    assert (old / "history.mcv").read_bytes() == b"someone else's"
    assert old / "history.mcv" in report.kept and report.reasons[old / "history.mcv"] == (
        vault.CHANGED
    )


def test_a_file_over_the_size_limit_is_not_wiped_even_if_the_hash_matches(
    both_folders, monkeypatch
):
    """Guard: the size cap on the open handle (the early filter is out of the way here)."""
    old = both_folders / "moodcheck"
    data = b"x" * 64
    (old / "history.mcv").write_bytes(data)
    _handle_path(monkeypatch)
    monkeypatch.setattr(vault, "MAX_FILE_BYTES", 8)
    report = vault.DeleteReport()
    vault.delete_vault(old_history={"history.mcv": _proof(data)}, report=report)
    assert (old / "history.mcv").read_bytes() == data
    assert report.reasons == {old / "history.mcv": vault.NOT_PROVEN}


def _failing_write(monkeypatch):
    def full(fd, data):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "write", full)


def test_a_write_error_mid_wipe_removes_the_file_and_says_it_was_not_wiped(
    both_folders, monkeypatch
):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    _failing_write(monkeypatch)
    report = vault.DeleteReport()
    assert vault.delete_vault(old_history=proof, report=report) is True
    assert not (old / "history.mcv").exists()
    assert report.unwiped == [old / "history.mcv"] and old / "history.mcv" in report.removed


def test_a_write_error_and_a_failing_unlink_keeps_the_file_with_the_error_reason(
    both_folders, monkeypatch
):
    old = both_folders / "moodcheck"
    proof = _proven("history.mcv")
    _failing_write(monkeypatch)
    real_unlink = os.unlink

    def no_unlink(path, *a, **k):
        if "history.mcv" in os.fsdecode(path):
            raise OSError(errno.EIO, "Input/output error")
        return real_unlink(path, *a, **k)

    monkeypatch.setattr(os, "unlink", no_unlink)
    report = vault.DeleteReport()
    with contextlib.suppress(vault.VaultError):
        vault.delete_vault(old_history=proof, report=report)
    assert report.kept == [old / "history.mcv"]
    assert report.reasons == {old / "history.mcv": vault.ERROR}
