"""Files the user asks Lisa to write must never land in Lisa's own data folder (#77).

`lisa history delete` removes only Lisa's files, so a plaintext copy saved there would
survive a delete. `report --out`, `history export` and `chat --save` all refuse such a path.
"""

import io
import os
import sys
from pathlib import Path

import pytest

from lisa_companion import cli, vault

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="symlinks")


@pytest.fixture
def data_dir(isolated_data_dir):
    isolated_data_dir.mkdir(parents=True, mode=0o700)
    return isolated_data_dir


def _argv(command, target):
    return {
        "export": ["history", "export", str(target)],
        "chat": ["chat", "--save", str(target)],
        "report": ["report", "--out", str(target)],
    }[command]


@pytest.fixture(autouse=True)
def _no_prompts(monkeypatch):
    """A refused path must be refused before any passphrase or chat input is asked for."""
    monkeypatch.setattr(sys, "stdin", io.StringIO("word " * 40 + "\ngood-bye\n"))

    def fail(*_a, **_k):
        raise AssertionError("asked for a passphrase before refusing the path")

    monkeypatch.setattr("getpass.getpass", fail)


COMMANDS = ["export", "chat", "report"]


def _assert_refused(command, target, capsys, data_dir):
    before = sorted(p.name for p in data_dir.iterdir())
    assert cli.main(_argv(command, target)) in (1, 2)
    err = capsys.readouterr().err
    assert "history folder" in err
    assert "somewhere else" in err  # tells the user what to do
    assert sorted(p.name for p in data_dir.iterdir()) == before
    assert not os.path.lexists(target)


@pytest.mark.parametrize("command", COMMANDS)
def test_path_inside_data_dir_is_refused(command, data_dir, capsys):
    _assert_refused(command, data_dir / "out.txt", capsys, data_dir)


@pytest.mark.parametrize("command", COMMANDS)
def test_path_in_a_subfolder_of_data_dir_is_refused(command, data_dir, capsys):
    (data_dir / "sub").mkdir()
    _assert_refused(command, data_dir / "sub" / "out.txt", capsys, data_dir)


@pytest.mark.parametrize("command", COMMANDS)
def test_dotdot_tricks_are_refused(command, data_dir, capsys, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    sneaky = tmp_path / "elsewhere" / ".." / "data-home" / "lisa" / "out.txt"
    _assert_refused(command, sneaky, capsys, data_dir)
    # also when the folder in the middle does not exist at all
    sneaky = tmp_path / "nope" / ".." / "data-home" / "lisa" / "out.txt"
    _assert_refused(command, sneaky, capsys, data_dir)


@POSIX_ONLY
@pytest.mark.parametrize("command", COMMANDS)
def test_symlinked_folder_into_data_dir_is_refused(command, data_dir, capsys, tmp_path):
    link = tmp_path / "shortcut"
    os.symlink(data_dir, link)
    _assert_refused(command, link / "out.txt", capsys, data_dir)


@POSIX_ONLY
@pytest.mark.parametrize("command", COMMANDS)
def test_dangling_symlink_file_into_data_dir_is_refused(command, data_dir, capsys, tmp_path):
    link = tmp_path / "link.txt"
    os.symlink(data_dir / "out.txt", link)
    before = sorted(p.name for p in data_dir.iterdir())
    argv = _argv(command, link) + (["--force"] if command == "report" else [])
    assert cli.main(argv) in (1, 2)
    assert "history folder" in capsys.readouterr().err
    assert sorted(p.name for p in data_dir.iterdir()) == before


@POSIX_ONLY
@pytest.mark.parametrize("command", COMMANDS)
def test_data_dir_that_is_itself_a_symlink(command, tmp_path, monkeypatch, capsys):
    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    link = tmp_path / "linked-data"
    os.symlink(real, link)
    monkeypatch.setenv("LISA_DATA_DIR", str(link))
    _assert_refused(command, real / "out.txt", capsys, real)


def test_data_dir_itself_is_refused(data_dir):
    assert vault.is_in_data_dir(data_dir)
    assert vault.is_in_data_dir(data_dir / "x" / "y")
    assert not vault.is_in_data_dir(data_dir.parent / "lisa-other" / "x")
    assert not vault.is_in_data_dir(data_dir.parent / "x")


def test_outside_path_still_works_for_chat(data_dir, tmp_path):
    out = tmp_path / "talk.txt"
    assert cli.main(_argv("chat", out)) == 0
    assert out.exists()


def test_bad_data_dir_setting_does_not_block_chat_save(tmp_path, monkeypatch):
    monkeypatch.setenv("LISA_DATA_DIR", "relative/path")
    out = tmp_path / "talk.txt"
    assert cli.main(_argv("chat", out)) == 0
    assert out.exists()


def test_old_moodcheck_folder_is_protected_too(data_dir, tmp_path):
    legacy = data_dir.parent / "moodcheck"
    legacy.mkdir()
    assert vault.is_in_data_dir(legacy / "x.json")


def test_other_spelling_of_the_folder_is_caught_by_file_identity(data_dir, monkeypatch):
    # Pretend the file system names the folder differently (case-insensitive): only the
    # identity check can match, because the strings differ.
    other = data_dir.parent / "LISA-ALIAS" / "x.json"
    real_samefile = os.path.samefile
    monkeypatch.setattr(
        os.path,
        "samefile",
        lambda a, b: str(a).endswith("LISA-ALIAS") or real_samefile(a, b),
    )
    assert vault.is_in_data_dir(other)


@POSIX_ONLY
def test_unreadable_parent_does_not_crash_the_check(data_dir, tmp_path):
    locked = tmp_path / "locked"
    (locked / "inner").mkdir(parents=True)
    locked.chmod(0)
    try:
        assert vault.is_in_data_dir(locked / "inner" / "out.json") is False
    finally:
        locked.chmod(0o700)


def test_report_says_inside_before_already_exists(data_dir, capsys):
    existing = data_dir / "history.lisa"
    existing.write_bytes(b"x")
    assert cli.main(["report", "--out", str(existing)]) == 1
    assert "history folder" in capsys.readouterr().err


def test_unrelated_sibling_is_not_refused(tmp_path, monkeypatch):
    live = tmp_path / "work" / "lisa"
    live.mkdir(parents=True)
    monkeypatch.setenv("LISA_DATA_DIR", str(live))
    assert not vault.is_in_data_dir(tmp_path / "work" / "moodcheck" / "x.json")


def test_unusable_path_does_not_crash_the_check(data_dir):
    assert vault.is_in_data_dir(Path("a\x00b")) is False


def test_lisa_folder_is_protected_when_only_moodcheck_is_live(tmp_path, monkeypatch):
    base = tmp_path / "xdg"
    (base / "moodcheck").mkdir(parents=True)
    (base / "lisa").mkdir()
    monkeypatch.setenv("LISA_DATA_DIR", str(base / "moodcheck"))
    assert vault.is_in_data_dir(base / "lisa" / "x.json")
    assert not vault.is_in_data_dir(base / "other" / "x.json")
