"""An encrypted, passphrase-protected local history of check-in results.

What is stored: check-in results (measure, UTC time, answers, total, band, the self-harm
flag, the difficulty answer) and, if the user wrote one, their personal safety plan (see
``safety_plan.py``): a mapping of section name to a list of short text entries. Never chat
text. The plan lives in the same encrypted payload under the key ``safety_plan``; files
without it are read as "no plan".

File format (``history.lisa``): one line of compact JSON (the header: format version,
key-derivation name and parameters, base64 salt and nonce, a key check), a newline, then
the AES-256-GCM ciphertext of a JSON payload. The header bytes are the GCM associated
data, so changing any header byte makes decryption fail.

The passphrase goes through Argon2id (parameters from the ``cryptography`` documentation),
or scrypt where the OpenSSL build has no Argon2id. HKDF-SHA256 then splits that output
into two keys with different labels: one for AES-GCM, one for the key check (an HMAC of a
constant). The check lets a wrong passphrase be reported quickly; a header edit looks the
same as a wrong passphrase. There is no recovery: lose the passphrase and the history is
gone.

Writes take an exclusive lock on a ``.lock`` file in the data directory (``fcntl.flock``
on POSIX, ``msvcrt.locking`` on Windows) and re-read the current file first, so two
Lisa processes do not lose each other's records. A new file is published with
``os.link`` so it can never replace an existing one (where hard links are unsupported,
``O_EXCL`` on the final name is the fallback; a crash then can leave a partial file).

This protects the file against someone who copies it, and detects edits to it. It does not
detect a rollback to an older copy, deletion, or substitution of another vault made with
the same passphrase. It does not protect against malware on an unlocked computer or
against a weak passphrase. Every save writes a new file, so blocks of earlier versions may
stay on disk until the file system reuses them.

Sources: https://cryptography.io/en/latest/hazmat/primitives/aead/ and
https://cryptography.io/en/latest/hazmat/primitives/key-derivation-functions/
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import errno
import fnmatch
import hashlib
import hmac
import json
import os
import secrets
import stat
import sys
import time
import unicodedata
import warnings
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

FORMAT_VERSION = 1
# A file that holds a safety plan is written with this version, so a Lisa from before safety
# plans refuses to open it (and so cannot rewrite it and silently drop the plan). Files
# without a plan keep version 1.
PLAN_FORMAT_VERSION = 2
_READABLE_VERSIONS = (FORMAT_VERSION, PLAN_FORMAT_VERSION)
FILE_NAME = "history.lisa"
MIN_PASSPHRASE_LENGTH = 8  # characters other than whitespace
LOCK_NAME = ".lock"
LOCK_WAIT_SECONDS = 10.0
DIRECTORY_NAME = "lisa"
# Names used before the project was renamed from moodcheck. Existing histories keep working.
LEGACY_FILE_NAME = "history.mcv"
LEGACY_DIRECTORY_NAME = "moodcheck"
LEGACY_DATA_DIR_VARIABLE = "MOODCHECK_DATA_DIR"
_legacy_variable_warned = False  # the deprecation warning shows once per process
# Everything Lisa ever writes inside the data folder, in one place. ``delete_vault``, the
# privacy page and the tests all read these, so a new file cannot be added without being
# deleted, listed and tested. The per-file temp copies are written while saving.
OWNED_FILE_NAMES = (FILE_NAME, LEGACY_FILE_NAME, LOCK_NAME)
OWNED_TEMP_PATTERNS = tuple(f".{name}.*.tmp" for name in (FILE_NAME, LEGACY_FILE_NAME))
_FORMATS = ("lisa-vault", "moodcheck-vault")  # the first is written; both are read
MAX_FILE_BYTES = 64 * 1024 * 1024
# Key-derivation labels are part of the file format, not branding. They keep their original
# values so a history saved before the rename still decrypts. Do not "fix" the names.
_KEY_CHECK_LABEL = b"moodcheck-vault-key-check"
_ENC_INFO = b"moodcheck vault enc v1"
_CHECK_INFO = b"moodcheck vault check v1"

NO_RECOVERY_WARNING = (
    "There is NO recovery: if you forget this passphrase, your saved history cannot be "
    "read by anyone, including the author of this program."
)
DELETE_NOTE = (
    "The file was overwritten once with random data and removed. On SSDs, with journaling "
    "or snapshot file systems, and in backups, old copies can survive: full-disk "
    "encryption is the dependable protection."
)
EXPORT_WARNING = (
    "The exported file is NOT encrypted. Anyone who can read it can read your results. "
    "Keep it somewhere private and delete it when you no longer need it."
)


class VaultError(Exception):
    """Base class; the message is safe to show to the user."""


class PartialDeleteError(VaultError):
    """The history was deleted, but some other Lisa entry could not be and was left in place."""


class VaultLocationError(VaultError):
    """The data directory is unsafe to use (a symlink, or owned by someone else)."""


class VaultExistsError(VaultError):
    """A history file is already there."""


class VaultMissingError(VaultError):
    """There is no history file yet."""


class WrongPassphraseError(VaultError):
    """The passphrase does not match this history file."""


class VaultCorruptError(VaultError):
    """The file is damaged, was changed, or is not a lisa history file."""


class NoTerminalError(VaultError):
    """A passphrase was needed but there is no interactive terminal to type it in."""


class WeakPassphraseError(VaultError):
    """The new passphrase is too short."""


@dataclass(frozen=True)
class Kdf:
    """A key-derivation function and its parameters."""

    name: str  # "argon2id" or "scrypt"
    params: dict[str, int]

    def derive(self, passphrase: str, salt: bytes) -> bytes:
        material = _normalise(passphrase)
        try:
            if self.name == "argon2id":
                return Argon2id(
                    salt=salt,
                    length=32,
                    iterations=self.params["iterations"],
                    lanes=self.params["lanes"],
                    memory_cost=self.params["memory_cost"],
                ).derive(material)
            if self.name == "scrypt":
                return Scrypt(
                    salt=salt,
                    length=32,
                    n=self.params["n"],
                    r=self.params["r"],
                    p=self.params["p"],
                ).derive(material)
        except UnsupportedAlgorithm:
            raise VaultError(f"this system's cryptography library cannot run {self.name}") from None
        except (ValueError, KeyError, MemoryError):
            raise VaultCorruptError(
                "the history file uses key settings this system cannot run"
            ) from None
        raise VaultCorruptError("the history file uses an unknown key-derivation method")

    def check_limits(self) -> None:
        """Refuse parameters a damaged or hostile file could use to exhaust memory."""
        limits = {
            "argon2id": {"iterations": 10, "lanes": 8, "memory_cost": 2**19},  # 512 MiB
            "scrypt": {"n": 2**18, "r": 8, "p": 4},
        }.get(self.name)
        if limits is None or set(self.params) != set(limits):
            raise VaultCorruptError("the history file uses an unknown key-derivation method")
        for key, top in limits.items():
            value = self.params[key]
            if type(value) is not int or not 1 <= value <= top:
                raise VaultCorruptError("the history file has invalid key settings")


# RFC 9106 section 4, second recommended option (64 MiB), so a laptop with little
# free memory can still unlock the history. https://www.rfc-editor.org/rfc/rfc9106#section-4
ARGON2ID_PARAMS = {"iterations": 3, "lanes": 4, "memory_cost": 2**16}
SCRYPT_PARAMS = {"n": 2**17, "r": 8, "p": 1}


def _argon2id_available() -> bool:
    try:
        Argon2id(salt=b"\0" * 16, length=32, iterations=1, lanes=1, memory_cost=8).derive(b"probe")
    except UnsupportedAlgorithm:
        return False
    return True


def default_kdf() -> Kdf:
    """Argon2id with the documented parameters; scrypt if Argon2id is unavailable."""
    if _argon2id_available():
        return Kdf("argon2id", dict(ARGON2ID_PARAMS))
    return Kdf("scrypt", dict(SCRYPT_PARAMS))


def _normalise(passphrase: str) -> bytes:
    return unicodedata.normalize("NFC", passphrase).encode("utf-8")


def check_new_passphrase(passphrase: str) -> None:
    if len("".join(passphrase.split())) < MIN_PASSPHRASE_LENGTH:
        raise WeakPassphraseError(
            f"the passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters long, "
            "not counting spaces"
        )


# --- location -------------------------------------------------------------------------


def default_data_dir() -> Path:
    """``$LISA_DATA_DIR``, else the platform's per-user data directory plus ``lisa``.

    Two fallbacks keep an upgrade from losing history: ``$MOODCHECK_DATA_DIR`` is read (with
    a deprecation warning, shown once per process) when ``LISA_DATA_DIR`` is unset, and an
    existing ``moodcheck`` directory is used while no ``lisa`` directory exists yet.
    """
    name = "LISA_DATA_DIR"
    override = os.environ.get(name)
    if not override and os.environ.get(LEGACY_DATA_DIR_VARIABLE):
        global _legacy_variable_warned
        name, override = LEGACY_DATA_DIR_VARIABLE, os.environ[LEGACY_DATA_DIR_VARIABLE]
        if not _legacy_variable_warned:
            warnings.warn(
                f"{LEGACY_DATA_DIR_VARIABLE} is deprecated; set LISA_DATA_DIR instead",
                FutureWarning,
                stacklevel=2,
            )
            _legacy_variable_warned = True  # after warn(): under -W error it is not "used up"
    if override:
        path = Path(override)
        if not path.is_absolute():
            raise VaultLocationError(f"{name} must be an absolute path")
        return path
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", ""))
        fallback: tuple[str, ...] = ("AppData", "Roaming")
    elif sys.platform == "darwin":
        base = Path()
        fallback = ("Library", "Application Support")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", ""))
        fallback = (".local", "share")
    # A relative base is ignored (the XDG rule): the working directory must not pick the file.
    if not base.is_absolute():
        try:
            base = Path.home().joinpath(*fallback)
        except (RuntimeError, KeyError, OSError) as exc:
            raise VaultLocationError("cannot find your home directory") from exc
    current, legacy = base / DIRECTORY_NAME, base / LEGACY_DIRECTORY_NAME
    # Use the old directory while it holds the only history, even if an empty ``lisa``
    # directory has appeared, so the old history is never silently left behind.
    if not _history_in_current(current) and _exists(legacy / LEGACY_FILE_NAME):
        return legacy
    return current


def _history_in_current(current: Path) -> bool:
    """Whether ``lisa`` holds ``history.lisa``. Refuses to guess when it cannot look.

    If the folder cannot be read, falling back to the old ``moodcheck`` history would show,
    add to or delete the wrong history without a word, so this fails with a plain message.
    """
    try:
        os.stat(current / FILE_NAME)
    except PermissionError as exc:
        raise VaultLocationError(
            f"cannot read {current} ({_why(exc)}), so Lisa cannot tell which history is "
            "yours. Fix the folder's permissions and try again"
        ) from exc
    except (OSError, ValueError):
        return False
    return True


def _exists(path: Path) -> bool:
    """``Path.exists`` that answers False when the path cannot be checked.

    Python 3.14 already behaves this way; on 3.10 to 3.13 ``Path.exists`` raises
    ``PermissionError`` for a file inside an unreadable folder, which would crash before
    the caller can say what was not checked. Only used for the old ``moodcheck`` folder:
    an unreadable one is reported by ``delete_vault`` and never chosen as the live folder.
    """
    return os.path.exists(path)


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except (OSError, ValueError):
        return False


def is_in_data_dir(path: Path, directory: Path | None = None) -> bool:
    """Whether ``path`` is Lisa's data folder (or the old ``moodcheck`` one) or inside it.

    Links and ``..`` are resolved first, so a symlink into the folder or a path that climbs
    out and back in is caught. The path need not exist yet. Each existing parent is also
    compared by file identity, so a different spelling (upper case on a case-insensitive
    file system, a short name) of the same folder is caught.
    """
    try:
        root = Path(os.path.realpath(directory or default_data_dir()))
        roots = [root]
        # The other of the two names (current and pre-rename) next to the live folder is
        # protected too when it exists: it becomes the live folder after a migration.
        names = (DIRECTORY_NAME, LEGACY_DIRECTORY_NAME)
        if os.path.normcase(root.name) in names:
            for name in names:
                sibling = root.with_name(name)
                if os.path.normcase(root.name) != name and os.path.isdir(sibling):
                    roots.append(sibling)
        target = Path(os.path.realpath(path))
    except (OSError, ValueError):
        return False  # an unusable path cannot be written; the writer reports why
    for candidate in (target, *target.parents):
        for folder in roots:
            if os.path.normcase(candidate) == os.path.normcase(folder):
                return True
            if _same_file(candidate, folder):
                return True
    return False


def data_dir_refusal(path: Path) -> str:
    """The message for an output path that ``is_in_data_dir`` refused."""
    return (
        f"{path} is in your history folder. A file saved there is not encrypted, and "
        "`lisa history delete` would leave it behind. "
        "Choose a file somewhere else, such as your home or Documents folder."
    )


def is_owned_name(name: str) -> bool:
    """Whether a file name inside the data folder is one Lisa writes."""
    return name in OWNED_FILE_NAMES or any(
        fnmatch.fnmatchcase(name, p) for p in OWNED_TEMP_PATTERNS
    )


def owned_files(directory: Path | None = None) -> list[Path]:
    """Lisa's files in the data folder that exist now: temp copies, then the history files,
    then the lock. Links are listed, never followed; the folder itself is never listed.
    """
    directory = directory or default_data_dir()
    if directory.is_symlink() or not directory.is_dir():
        return []
    found = [p for p in directory.iterdir() if is_owned_name(p.name)]
    order = {name: i for i, name in enumerate(OWNED_FILE_NAMES)}
    return sorted(found, key=lambda p: (order.get(p.name, -1), p.name))


def history_file_name(directory: Path) -> str:
    """Name of the history file in ``directory`` (the old name if only that one exists)."""
    return _history_name(directory)


def _history_name(directory: Path) -> str:
    """``history.lisa``, or ``history.mcv`` if only that older file is in ``directory``."""
    current = directory / FILE_NAME
    legacy = directory / LEGACY_FILE_NAME
    if (
        not current.exists()
        and not current.is_symlink()
        and (legacy.exists() or legacy.is_symlink())
    ):
        return LEGACY_FILE_NAME
    return FILE_NAME


def _secure_directory(directory: Path, create: bool) -> None:
    """Make sure ``directory`` exists (if ``create``) and is private to this user.

    A directory Lisa creates is made 0700. One that already exists is never
    changed: if other users can reach it, the user is told to fix it.
    """
    try:
        if directory.is_symlink():
            raise VaultLocationError(f"{directory} is a symbolic link; refusing to use it")
        if create:
            try:
                directory.parent.mkdir(parents=True, exist_ok=True)
                directory.mkdir(mode=0o700)
                if os.name == "posix":
                    directory.chmod(0o700)  # our own new directory: independent of the umask
            except FileExistsError:
                pass
        info = directory.lstat()
    except FileNotFoundError:
        raise VaultMissingError("there is no saved history yet") from None
    except OSError as exc:
        raise VaultLocationError(f"cannot use {directory}: {exc.strerror}") from None
    if not directory.is_dir():
        raise VaultLocationError(f"{directory} is not a directory")
    if os.name == "posix":
        if info.st_uid != os.getuid():
            raise VaultLocationError(f"{directory} is owned by another user; refusing to use it")
        if info.st_mode & 0o077:
            raise VaultLocationError(
                f"{directory} can be read by other users. Make it private with: "
                f"chmod 700 {directory}"
            )


@contextmanager
def _locked(directory: Path) -> Iterator[None]:
    """Hold an exclusive lock on ``directory/.lock`` (waits up to ``LOCK_WAIT_SECONDS``)."""
    lock_path = directory / LOCK_NAME
    try:
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except OSError as exc:
        raise VaultError(f"cannot lock the history: {exc.strerror}") from None
    try:
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                _try_lock(fd)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise VaultError(
                        "another Lisa command is using the history; try again"
                    ) from None
                time.sleep(0.05)
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                _unlock_fd(fd)
    finally:
        os.close(fd)


def _try_lock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_fd(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)


# --- file format ----------------------------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: Any) -> bytes:
    if not isinstance(text, str):
        raise VaultCorruptError("the history file header is damaged")
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise VaultCorruptError("the history file header is damaged") from None


def _subkeys(master: bytes) -> tuple[bytes, bytes]:
    """(encryption key, key-check key) from the KDF output, with HKDF-SHA256."""
    enc = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_ENC_INFO).derive(master)
    check = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_CHECK_INFO).derive(master)
    return enc, check


def _key_check(check_key: bytes) -> str:
    return hmac.new(check_key, _KEY_CHECK_LABEL, hashlib.sha256).hexdigest()


def _header_bytes(
    kdf: Kdf, salt: bytes, nonce: bytes, check_key: bytes, version: int = FORMAT_VERSION
) -> bytes:
    header = {
        "format": "lisa-vault",
        "version": version,
        "kdf": kdf.name,
        "kdf_params": kdf.params,
        "salt": _b64(salt),
        "nonce": _b64(nonce),
        "cipher": "aes-256-gcm",
        "key_check": _key_check(check_key),
    }
    return json.dumps(header, sort_keys=True, separators=(",", ":")).encode("ascii")


def _parse(blob: bytes) -> tuple[bytes, dict[str, Any], bytes]:
    """Split a file into (header bytes, parsed header, ciphertext)."""
    header_bytes, sep, ciphertext = blob.partition(b"\n")
    if not sep:
        raise VaultCorruptError("this is not a lisa history file")
    try:
        header = json.loads(header_bytes)
    except (ValueError, RecursionError):
        raise VaultCorruptError("this is not a lisa history file") from None
    if not isinstance(header, dict) or header.get("format") not in _FORMATS:
        raise VaultCorruptError("this is not a lisa history file")
    if header.get("version") not in _READABLE_VERSIONS or header.get("cipher") != "aes-256-gcm":
        raise VaultCorruptError("this history file was written by a different version of Lisa")
    return header_bytes, header, ciphertext


# --- safety plan ------------------------------------------------------------------------

Plan = dict[str, list[str]]
MAX_PLAN_SECTIONS = 12
MAX_PLAN_ENTRIES = 30  # per section
MAX_ENTRY_CHARS = 500


def _valid_plan(plan: Any) -> bool:
    return (
        isinstance(plan, dict)
        and len(plan) <= MAX_PLAN_SECTIONS
        and all(
            isinstance(key, str)
            and isinstance(entries, list)
            and len(entries) <= MAX_PLAN_ENTRIES
            and all(isinstance(e, str) and len(e) <= MAX_ENTRY_CHARS for e in entries)
            for key, entries in plan.items()
        )
    )


# --- records --------------------------------------------------------------------------

RECORD_KEYS = ("measure", "timestamp", "answers", "total", "band", "self_harm", "difficulty")


def make_record(result: Any, now: datetime | None = None) -> dict[str, Any]:
    """A storable record from a screening ``Result``. Holds no chat text."""
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return {
        "measure": result.measure_id,
        "timestamp": moment.isoformat(timespec="seconds"),
        "answers": list(result.answers),
        "total": result.total,
        "band": result.band,
        "self_harm": bool(result.self_harm),
        "difficulty": result.difficulty,
    }


def _valid_record(record: Any) -> bool:
    return (
        isinstance(record, dict)
        and set(record) == set(RECORD_KEYS)
        and isinstance(record["measure"], str)
        and isinstance(record["timestamp"], str)
        and isinstance(record["answers"], list)
        and all(type(a) is int for a in record["answers"])
        and type(record["total"]) is int
        and isinstance(record["band"], str)
        and type(record["self_harm"]) is bool
        and (record["difficulty"] is None or type(record["difficulty"]) is int)
    )


# --- files ----------------------------------------------------------------------------


def _why(exc: OSError) -> str:
    return exc.strerror or "unknown error"


def _read_file(path: Path) -> bytes:
    # O_NONBLOCK: opening a FIFO in place of the file must not wait for a writer.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        raise VaultMissingError("there is no saved history yet") from None
    except OSError as exc:
        raise VaultError(f"cannot read the history file: {_why(exc)}") from None
    try:
        with os.fdopen(fd, "rb") as fh:
            if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                raise VaultError("the history file is not a regular file")
            blob = fh.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise VaultError(f"cannot read the history file: {_why(exc)}") from None
    if len(blob) > MAX_FILE_BYTES:
        raise VaultCorruptError("the history file is far too large to be a lisa history")
    return blob


def _fsync_directory(directory: Path) -> None:
    if os.name != "posix":
        return
    with contextlib.suppress(OSError):
        fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _write_new_file(path: Path, data: bytes) -> None:
    """Create ``path`` (0600, must not exist), write, fsync. Remove it again on failure."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


_NO_HARD_LINKS = {
    getattr(errno, name)
    for name in ("EPERM", "ENOTSUP", "EOPNOTSUPP", "ENOSYS")
    if hasattr(errno, name)
}


def _publish(directory: Path, blob: bytes, replace: bool) -> None:
    """Put ``blob`` at the history path via a temp file.

    ``replace=False`` never replaces an existing file (``os.link`` fails if the name is
    taken); on file systems without hard links it falls back to ``O_EXCL`` on the final
    name, which is not atomic.
    """
    name = _history_name(directory)
    final = directory / name
    tmp = directory / f".{name}.{secrets.token_hex(8)}.tmp"
    try:
        _write_new_file(tmp, blob)
        if replace:
            os.replace(tmp, final)
        else:
            try:
                os.link(tmp, final)
            except FileExistsError:
                raise
            except OSError as exc:
                if exc.errno not in _NO_HARD_LINKS:
                    raise
                _write_new_file(final, blob)
    except FileExistsError:
        raise VaultExistsError(f"a history file already exists at {final}") from None
    except OSError as exc:
        raise VaultError(f"cannot save the history file: {_why(exc)}") from None
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
    _fsync_directory(directory)


def _encode(
    kdf: Kdf,
    salt: bytes,
    enc: bytes,
    check: bytes,
    records: list[dict[str, Any]],
    plan: Plan | None = None,
) -> bytes:
    nonce = secrets.token_bytes(12)  # fresh for every write
    version = FORMAT_VERSION if plan is None else PLAN_FORMAT_VERSION
    header = _header_bytes(kdf, salt, nonce, check, version)
    body: dict[str, Any] = {"records": records}
    if plan is not None:
        body["safety_plan"] = plan
    payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
    return header + b"\n" + AESGCM(enc).encrypt(nonce, payload, header)


def _header_fields(header: dict[str, Any]) -> tuple[Kdf, bytes, bytes]:
    try:
        kdf = Kdf(str(header["kdf"]), dict(header["kdf_params"]))
    except (KeyError, TypeError, ValueError):
        raise VaultCorruptError("the history file header is damaged") from None
    kdf.check_limits()
    salt = _unb64(header.get("salt"))
    nonce = _unb64(header.get("nonce"))
    if len(salt) != 16 or len(nonce) != 12:
        raise VaultCorruptError("the history file header is damaged")
    return kdf, salt, nonce


def _decrypt(
    enc: bytes, nonce: bytes, ciphertext: bytes, header_bytes: bytes
) -> tuple[list[dict[str, Any]], Plan | None]:
    try:
        plain = AESGCM(enc).decrypt(nonce, ciphertext, header_bytes)
    except InvalidTag:
        raise VaultCorruptError(
            "the history file has been changed or is damaged and cannot be read; "
            "it was left untouched"
        ) from None
    return _load_records(plain)


def _key_matches(header: dict[str, Any], check: bytes) -> bool:
    expected = header.get("key_check")
    return isinstance(expected, str) and hmac.compare_digest(expected, _key_check(check))


def _unlock(
    blob: bytes, passphrase: str
) -> tuple[tuple[bytes, bytes], Kdf, bytes, list[dict[str, Any]], Plan | None]:
    """Decrypt a history file's bytes. ``WrongPassphraseError`` or ``VaultCorruptError``."""
    header_bytes, header, ciphertext = _parse(blob)
    kdf, salt, nonce = _header_fields(header)
    keys = _subkeys(kdf.derive(passphrase, salt))
    if not _key_matches(header, keys[1]):
        raise WrongPassphraseError("wrong passphrase, or the file's key settings were changed")
    records, plan = _decrypt(keys[0], nonce, ciphertext, header_bytes)
    return keys, kdf, salt, records, plan


def history_files(directory: Path) -> list[Path]:
    """The history files in ``directory`` under either name. A link is listed, never followed;
    a folder that cannot be read lists nothing."""
    paths = (directory / FILE_NAME, directory / LEGACY_FILE_NAME)
    return [path for path in paths if os.path.lexists(path)]


def check_history_file(path: Path) -> None:
    """Check that ``path`` is a history file Lisa could open with the right passphrase.

    Raises ``VaultLocationError`` when its folder is one Lisa refuses to use (a link, another
    user's, or open to other users) and ``VaultCorruptError`` or ``VaultError`` when the file
    is damaged, unreadable or not a Lisa history. No passphrase is involved.
    """
    _secure_directory(path.parent, create=False)
    _header_fields(_parse(_read_file(path))[1])


def passphrase_proof(path: Path, passphrase: str) -> str:
    """Show that ``passphrase`` opens this one history file; return the file's fingerprint.

    Unlike ``Vault.open`` this names the file, so each of two history files in one folder is
    checked on its own. The fingerprint (SHA-256 of the encrypted file) says nothing about
    the passphrase; a caller keeps it instead of the passphrase and compares it with
    ``file_fingerprint`` later, to know the file it is about to delete is the one that was
    opened. Raises like ``Vault.open``.
    """
    _secure_directory(path.parent, create=False)
    blob = _read_file(path)
    _unlock(blob, passphrase)
    return hashlib.sha256(blob).hexdigest()


def file_fingerprint(path: Path) -> str | None:
    """SHA-256 of the file as it is now, or None if it cannot be read (or is a link)."""
    try:
        return hashlib.sha256(_read_file(path)).hexdigest()
    except VaultError:
        return None


class Vault:
    """An unlocked history. Build one with ``create`` or ``open``."""

    def __init__(
        self,
        directory: Path,
        keys: tuple[bytes, bytes],
        kdf: Kdf,
        salt: bytes,
        records: list[dict[str, Any]],
        plan: Plan | None = None,
    ) -> None:
        self.directory = directory
        self._enc, self._check = keys  # kept for this session only
        self._kdf = kdf
        self._salt = salt
        self._records = records
        self._plan = plan

    @property
    def path(self) -> Path:
        return self.directory / _history_name(self.directory)

    # construction

    @classmethod
    def exists(cls, directory: Path | None = None) -> bool:
        directory = directory or default_data_dir()
        try:
            path = directory / _history_name(directory)
            return path.exists() or path.is_symlink()
        except OSError as exc:
            raise VaultError(f"cannot check for the history file: {_why(exc)}") from None

    @classmethod
    def create(
        cls, passphrase: str, directory: Path | None = None, kdf: Kdf | None = None
    ) -> Vault:
        """Make a new, empty history. Never replaces an existing file."""
        directory = directory or default_data_dir()
        check_new_passphrase(passphrase)
        _secure_directory(directory, create=True)
        kdf = kdf or default_kdf()
        salt = secrets.token_bytes(16)
        keys = _subkeys(kdf.derive(passphrase, salt))
        with _locked(directory):
            if cls.exists(directory):
                raise VaultExistsError(
                    f"a history file already exists at {directory / _history_name(directory)}"
                )
            _publish(directory, _encode(kdf, salt, *keys, []), replace=False)
        return cls(directory, keys, kdf, salt, [])

    @classmethod
    def open(cls, passphrase: str, directory: Path | None = None) -> Vault:
        """Unlock the history. Raises ``WrongPassphraseError`` or ``VaultCorruptError``."""
        directory = directory or default_data_dir()
        _secure_directory(directory, create=False)
        blob = _read_file(directory / _history_name(directory))
        keys, kdf, salt, records, plan = _unlock(blob, passphrase)
        return cls(directory, keys, kdf, salt, records, plan)

    # operations

    def records(self) -> list[dict[str, Any]]:
        """All records, oldest first."""
        return sorted((dict(r) for r in self._records), key=lambda r: r["timestamp"])

    def _reload(self) -> tuple[list[dict[str, Any]], Plan | None]:
        """The records and plan currently on disk. Call with the lock held."""
        header_bytes, header, ciphertext = _parse(_read_file(self.path))
        kdf, salt, nonce = _header_fields(header)
        if kdf != self._kdf or salt != self._salt or not _key_matches(header, self._check):
            raise VaultError(
                "the history file was replaced by another program; run the command again"
            )
        return _decrypt(self._enc, nonce, ciphertext, header_bytes)

    def refresh(self) -> list[dict[str, Any]]:
        """Re-read the file (other programs may have added records) and return all records.

        Raises ``VaultError`` if the file is gone or was replaced by another history.
        """
        with _locked(self.directory):
            self._records, self._plan = self._reload()
        return self.records()

    def add(self, result: Any, now: datetime | None = None) -> dict[str, Any]:
        """Append a record. Re-reads the file under a lock so other writers' records stay."""
        record = make_record(result, now)
        with _locked(self.directory):
            current, plan = self._reload()
            records = [*current, record]
            blob = _encode(self._kdf, self._salt, self._enc, self._check, records, plan)
            _publish(self.directory, blob, replace=True)
            self._records, self._plan = records, plan
        return record

    def safety_plan(self) -> Plan | None:
        """The saved safety plan (a copy), or ``None`` if there is none."""
        return None if self._plan is None else {k: list(v) for k, v in self._plan.items()}

    def set_safety_plan(self, plan: Plan) -> None:
        """Save ``plan`` (replacing any earlier one), keeping every record."""
        if not _valid_plan(plan):
            raise VaultError("the safety plan is too large or malformed")
        with _locked(self.directory):
            records, _ = self._reload()
            blob = _encode(self._kdf, self._salt, self._enc, self._check, records, plan)
            _publish(self.directory, blob, replace=True)
            self._records, self._plan = records, {k: list(v) for k, v in plan.items()}

    def clear_safety_plan(self) -> None:
        """Remove the plan and keep the records. If the file then holds nothing at all, it is
        overwritten and removed like ``delete_vault`` does, so no empty file is left behind.
        """
        target = self.path  # fixed now: the property changes once this file is gone
        try:
            for path in (self.directory, target):
                if path.is_symlink():
                    raise VaultLocationError(f"{path} is a symbolic link; refusing to use it")
            with _locked(self.directory):  # one lock for the check and the removal
                records, _ = self._reload()
                if records:
                    blob = _encode(self._kdf, self._salt, self._enc, self._check, records, None)
                    _publish(self.directory, blob, replace=True)
                    self._records, self._plan = records, None
                    return
                problems: list[str] = []
                # Only the file in use; another history file beside it is left untouched.
                present = [target] if target.exists() or target.is_symlink() else []
                stale = [p for p in owned_files(self.directory) if p.name not in OWNED_FILE_NAMES]
                _delete_owned(present, stale, problems)
                if target.exists() or target.is_symlink():
                    raise VaultError(_still_there(problems))
            self._records, self._plan = [], None
            try:
                _remove_lock_and_directory(self.directory)
            except OSError as exc:
                problems.append(f"cannot remove {LOCK_NAME}: {_why(exc)}")
            if problems:
                raise PartialDeleteError(
                    "the safety plan and history were removed, but some other entries were "
                    "left in place: " + "; ".join(problems)
                )
        except OSError as exc:
            raise VaultError(f"cannot delete the safety plan: {_why(exc)}") from None

    def export(self, out: Path) -> None:
        """Write the records as plaintext JSON to a new file (0600). Never overwrites."""
        data = json.dumps({"records": self.records()}, indent=2).encode("utf-8") + b"\n"
        try:
            _write_new_file(out, data)
        except FileExistsError:
            raise VaultError(f"{out} already exists; choose a new file name") from None
        except OSError as exc:
            raise VaultError(f"cannot write {out}: {_why(exc)}") from None

    def change_passphrase(self, new_passphrase: str, kdf: Kdf | None = None) -> None:
        """Re-encrypt under a new passphrase with a new random salt."""
        check_new_passphrase(new_passphrase)
        new_kdf = kdf or self._kdf
        salt = secrets.token_bytes(16)
        keys = _subkeys(new_kdf.derive(new_passphrase, salt))
        with _locked(self.directory):
            records, plan = self._reload()
            _publish(self.directory, _encode(new_kdf, salt, *keys, records, plan), replace=True)
            self._enc, self._check = keys
            self._kdf, self._salt, self._records, self._plan = new_kdf, salt, records, plan


def _load_records(plain: bytes) -> tuple[list[dict[str, Any]], Plan | None]:
    try:
        payload = json.loads(plain)
    except (ValueError, RecursionError):
        raise VaultCorruptError("the history file has been damaged") from None
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list) or not all(_valid_record(r) for r in records):
        raise VaultCorruptError("the history file has been damaged")
    plan = payload.get("safety_plan")
    if plan is not None and not _valid_plan(plan):
        raise VaultCorruptError("the history file has been damaged")
    return records, plan


# Everything below that touches a file inside the data folder goes through the folder's open
# handle where the platform has one (``dir_fd``): the folder is opened once, without following
# a link, and each name is then looked at, opened and unlinked relative to that handle, so a
# folder swapped for a symlink after the check cannot redirect any of it. Windows has no
# ``dir_fd``; there the same steps run by path, as before, and the folder-swap window stays.
_DIR_FD = (
    hasattr(os, "O_DIRECTORY")
    and hasattr(os, "O_NOFOLLOW")
    and os.open in os.supports_dir_fd
    and os.stat in os.supports_dir_fd
    and os.unlink in os.supports_dir_fd
)


def _open_directory(directory: Path) -> int | None:
    """The folder as an open handle that is never a followed link; ``None`` where the platform
    has no ``dir_fd`` or the folder is not there. A link, or not a folder, is refused."""
    if not _DIR_FD:
        return None
    try:
        return os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except (FileNotFoundError, PermissionError):
        return None  # the listing of it will say what is wrong
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise VaultLocationError(
                f"{directory} is a symbolic link or not a folder; refusing to use it"
            ) from None
        raise


def _lstat(path: Path, dir_fd: int | None) -> os.stat_result:
    if dir_fd is None:
        return path.lstat()
    return os.stat(path.name, dir_fd=dir_fd, follow_symlinks=False)


def _open_in(path: Path, flags: int, dir_fd: int | None) -> int:
    if dir_fd is None:
        return os.open(path, flags)
    return os.open(path.name, flags, dir_fd=dir_fd)


def _unlink_in(path: Path, dir_fd: int | None) -> None:
    if dir_fd is None:
        path.unlink()
    else:
        os.unlink(path.name, dir_fd=dir_fd)


def _wipe_and_unlink(path: Path, *, wipe_links: bool = True, dir_fd: int | None = None) -> None:
    """Overwrite a file once with random bytes, fsync, unlink. A symlink is just unlinked.

    A hard-linked file is overwritten too (``wipe_links``): for the history itself every name
    is the user's own data. Pass False for temp copies, which are only unlinked, so a name
    that points at someone else's file is not damaged. With ``dir_fd`` (the open folder) every
    step is relative to it.
    """
    info = _lstat(path, dir_fd)
    if stat.S_ISLNK(info.st_mode):
        _unlink_in(path, dir_fd)
        return
    if not stat.S_ISREG(info.st_mode):
        raise VaultError(f"{path.name} is not a regular file; refusing to delete it")
    if info.st_nlink > 1 and not wipe_links:
        _unlink_in(path, dir_fd)
        return
    size = info.st_size
    flags = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = _open_in(path, flags, dir_fd)
    opened = os.fstat(fd)
    # The name may have been swapped (a FIFO, or a link to someone else's file) since lstat.
    if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (
        info.st_dev,
        info.st_ino,
    ):
        os.close(fd)
        raise VaultError(f"{path.name} changed while deleting; refusing to overwrite it")
    with os.fdopen(fd, "wb") as fh:
        remaining = size
        while remaining > 0:
            chunk = min(remaining, 1 << 20)
            fh.write(secrets.token_bytes(chunk))
            remaining -= chunk
        fh.flush()
        os.fsync(fh.fileno())
    _unlink_in(path, dir_fd)


def _still_the_file(path: Path, info: os.stat_result, dir_fd: int | None = None) -> bool:
    """Whether ``path`` still names the very file ``info`` (an ``fstat``) describes."""
    try:
        now = _lstat(path, dir_fd)
    except OSError:
        return False
    return stat.S_ISREG(now.st_mode) and (now.st_dev, now.st_ino) == (info.st_dev, info.st_ino)


# Why a history file was left in place (``DeleteReport.reasons``).
CHANGED = "changed"  # proven, but it changed or was replaced before the wipe
NOT_PROVEN = "not-proven"  # not on the proven list, or not a plain file Lisa may touch
READ_ONLY = "read-only"  # it could not be changed (read-only file or file system)
ERROR = "error"  # something else went wrong; the file may be partly overwritten
# What a successful ``_wipe_proven`` returns: wiped then removed, or removed without a wipe.
WIPED = "wiped"
UNWIPED = "unwiped"


def _wipe_proven(path: Path, fingerprint: str, dir_fd: int | None = None) -> str:
    """Wipe and unlink ``path`` only if it is the file ``fingerprint`` describes.

    Everything goes through one open handle, so the file proven is the file wiped: it is
    opened without following a link (and without waiting on a FIFO), must be a regular file
    with a single name, and its bytes are hashed from that handle. Just before the unlink
    the name must still point at the same file (looked up relative to ``dir_fd``). A swap in
    the instant between that last look and the unlink is still possible in theory; with
    ``dir_fd`` it can only happen inside the folder itself, which is not a link.

    Returns ``WIPED`` (overwritten, then removed), ``UNWIPED`` (removed but not overwritten:
    the file is read-only, or the overwrite failed) or the reason it was kept: ``CHANGED``,
    ``READ_ONLY`` or ``ERROR``, touching nothing it should not.
    """
    flags = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    read_only = False
    try:
        fd = _open_in(path, os.O_RDWR | flags, dir_fd)
    except OSError as exc:
        if exc.errno not in (errno.EACCES, errno.EPERM, errno.EROFS):
            return CHANGED
        try:
            fd = _open_in(path, os.O_RDONLY | flags, dir_fd)
        except OSError:
            return ERROR
        read_only = True
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return NOT_PROVEN  # a hard link: wiping it would overwrite the other name too
        if info.st_size > MAX_FILE_BYTES:
            return NOT_PROVEN
        blob = b""
        while len(blob) <= MAX_FILE_BYTES:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            blob += chunk
        if hashlib.sha256(blob).hexdigest() != fingerprint:
            return CHANGED
        if not _still_the_file(path, info, dir_fd):
            return CHANGED
        if not read_only:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                remaining = info.st_size
                while remaining > 0:
                    written = os.write(fd, secrets.token_bytes(min(remaining, 1 << 20)))
                    remaining -= written
                os.fsync(fd)
            except OSError:
                # Half overwritten: what is left is not the history any more. Remove it if
                # the name is still the file; the caller says it was not wiped properly.
                if not _still_the_file(path, info, dir_fd):
                    return ERROR
                read_only = True  # take the removal below, and report it as not wiped
            else:
                if not _still_the_file(path, info, dir_fd):
                    return CHANGED  # the name now points elsewhere: do not unlink it
        try:
            _unlink_in(path, dir_fd)
        except OSError as exc:
            return READ_ONLY if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS) else ERROR
        return UNWIPED if read_only else WIPED
    finally:
        os.close(fd)


@dataclass
class DeleteReport:
    """What ``delete_vault`` really did, by full path: history and temp files it removed, and
    the history files it left alone (a file the proof did not cover, or that changed).

    ``reasons`` says why each kept file was kept (``CHANGED``, ``NOT_PROVEN``, ``READ_ONLY``
    or ``ERROR``). ``unwiped`` lists removed files that could not be overwritten first (they
    are in ``removed`` too): a read-only file, or one where the overwrite failed."""

    removed: list[Path] = field(default_factory=list)
    kept: list[Path] = field(default_factory=list)
    reasons: dict[Path, str] = field(default_factory=dict)
    unwiped: list[Path] = field(default_factory=list)

    def keep(self, path: Path, reason: str) -> None:
        self.kept.append(path)
        self.reasons[path] = reason


def _remove_lock_and_directory(directory: Path, dir_fd: int | None = None) -> None:
    """After the file is gone: drop the lock file, and the directory if it is ours and empty."""
    with contextlib.suppress(FileNotFoundError):
        _unlink_in(directory / LOCK_NAME, dir_fd)
    if directory.name in (DIRECTORY_NAME, LEGACY_DIRECTORY_NAME):
        with contextlib.suppress(OSError):  # not empty, or not ours to remove
            directory.rmdir()


def _delete_owned(
    present: list[Path],
    stale: list[Path],
    problems: list[str],
    *,
    proven: Mapping[str, str] | None = None,
    report: DeleteReport | None = None,
    dir_fd: int | None = None,
) -> None:
    """History files first (so a stray entry cannot keep them alive), then temp copies. An
    entry that is not a regular file is reported in ``problems`` and skipped.

    With ``proven`` given, a history file goes only through ``_wipe_proven``; one that fails
    its check is left in place and recorded in ``report.kept``."""
    for target, is_history in [*((p, True) for p in present), *((p, False) for p in stale)]:
        try:
            if proven is not None and is_history:
                outcome = _wipe_proven(target, proven.get(target.name, ""), dir_fd)
                if report is not None:
                    if outcome in (WIPED, UNWIPED):
                        report.removed.append(target)
                        if outcome == UNWIPED:
                            report.unwiped.append(target)
                    else:
                        report.keep(target, outcome)
                continue
            _wipe_and_unlink(target, wipe_links=is_history, dir_fd=dir_fd)
            if report is not None:
                report.removed.append(target)
        except VaultError as exc:
            problems.append(str(exc))


def _still_there(problems: list[str]) -> str:
    message = "the history file is still there after deleting it"
    return f"{message}: {'; '.join(problems)}" if problems else message


def _is_link(path: Path) -> bool:
    """A symbolic link or, on Windows, a directory junction (which ``is_symlink`` misses)."""
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)  # Python 3.12+
    if is_junction is not None:
        return bool(is_junction())
    if sys.platform == "win32":
        # Python 3.10 and 3.11 have no ``is_junction``: read the reparse data ourselves.
        # Comparing resolved paths as text would also flag a plain folder whose name differs
        # only in letter case or 8.3 short form, and delete would then refuse it.
        try:
            return _is_reparse_link(os.lstat(path))
        except (OSError, ValueError):
            return False
    return False


_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_LINK_TAGS = (
    getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
    getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),  # a directory junction
)


def _is_reparse_link(info: os.stat_result) -> bool:
    """Whether a Windows ``lstat`` result is a symbolic link or a directory junction.

    Other reparse points (a OneDrive placeholder, a deduplicated file) are ordinary folders
    to the user and are not links. If the tag cannot be read, any reparse point counts as a
    link: refusing to delete through it is the safe side.
    """
    if not getattr(info, "st_file_attributes", 0) & _REPARSE_POINT:
        return False
    tag = getattr(info, "st_reparse_tag", None)
    return tag is None or tag in _LINK_TAGS


def other_default_dir() -> Path | None:
    """The other default data folder (``lisa`` or the old ``moodcheck``) next to the live one.

    Only when the location comes from the platform default, not from ``$LISA_DATA_DIR`` or
    ``$MOODCHECK_DATA_DIR``: a folder the user chose is never joined with a neighbour. Returns
    None when it does not exist, is a link, or there is no such pair.
    """
    if os.environ.get("LISA_DATA_DIR") or os.environ.get(LEGACY_DATA_DIR_VARIABLE):
        return None
    live = default_data_dir()
    names = {DIRECTORY_NAME: LEGACY_DIRECTORY_NAME, LEGACY_DIRECTORY_NAME: DIRECTORY_NAME}
    if live.name not in names:
        return None
    other = live.with_name(names[live.name])
    return other if other.is_dir() and not _is_link(other) else None


def delete_vault(
    directory: Path | None = None,
    *,
    old_history: Mapping[str, str] | None = None,
    report: DeleteReport | None = None,
) -> bool:
    """Overwrite the history file (and stale temp files) once with random bytes, unlink them.

    Also removes the lock file, and the directory if it is named ``lisa`` and empty.
    Returns False if there was nothing to delete. No passphrase is needed. Raises
    ``VaultError`` if the file is still there afterwards. See ``DELETE_NOTE`` for what this
    cannot guarantee.

    With no ``directory`` (the default location), the other default folder (the old
    ``moodcheck`` one, or ``lisa``) is emptied too, and first, so a half-done delete never
    leaves the old history as the only one. Both folders are always tried; if one fails,
    the other is still deleted and the errors are raised together at the end. The history
    files of the other folder are deleted only as far as ``old_history`` allows, when it is
    given: ``{name: fingerprint}`` for each history file (``history.lisa``, ``history.mcv``)
    the caller has shown to be the user's. A file is deleted only if its name is listed, it is
    a regular file, and ``file_fingerprint`` still equals the listed one when the folder is
    locked, right before the wipe. Anything else stays, including a file that appeared or
    changed after the proof, and an empty mapping deletes no old history file. Temp copies and
    the lock file still go. ``None`` (the terminal command) deletes everything Lisa-owned.

    Pass a ``DeleteReport`` as ``report`` to learn what really happened, even when this
    raises: it lists the files removed and the history files left alone, by full path.
    The proof is checked on one open handle (a link, a FIFO, a file with another hard link or
    a changed file is kept), and the wipe goes through that same handle.
    """
    report = report if report is not None else DeleteReport()
    if directory is not None:
        return _delete_in(directory, report=report)
    live = default_data_dir()
    try:
        other = other_default_dir()
    except OSError:
        other = None
    folders = (other, live) if other else (live,)
    deleted = False
    errors: list[tuple[Path, VaultError]] = []
    unreadable: list[tuple[Path, OSError]] = []
    cleaned: list[Path] = []  # folders where something was deleted and nothing went wrong
    for folder in folders:
        try:
            if folder != live:
                try:
                    owned_files(folder)
                except OSError as exc:  # cannot tell what is in it: say so, do not guess
                    unreadable.append((folder, exc))
                    continue
            if _delete_in(folder, proven=old_history if folder != live else None, report=report):
                deleted = True
                cleaned.append(folder)
        except VaultError as exc:
            errors.append((folder, exc))
    if not errors and not unreadable:
        return deleted
    if len(folders) == 1:
        raise errors[0][1]
    raise _combined_error(live, cleaned, errors, unreadable)


def remaining_history() -> Path | None:
    """After a delete at the default location: the history Lisa would still open, if any.

    A delete never follows a linked folder and can fail on one it may not change, yet
    ``default_data_dir`` can still pick such a folder. Callers use this so they never say
    "Deleted" while a history is about to show up as the user's own (issue #92).
    """
    try:
        folder = default_data_dir()
        return folder / _history_name(folder) if Vault.exists(folder) else None
    except (VaultError, OSError):
        return None


def remaining_text(path: Path) -> str:
    """What to say about the history that ``remaining_history`` found (no final full stop)."""
    lead = f"NOT everything was deleted: a history is still at {path}, and Lisa now uses it. "
    folder = path.parent
    try:
        folder_is_link = _is_link(folder)
    except OSError:
        folder_is_link = False
    if folder_is_link:
        return lead + (
            f"The folder {folder} is a link to another folder, and Lisa never deletes "
            "through a link. Remove that link yourself, or delete the history file in the "
            "folder it leads to"
        )
    if path.is_symlink():
        return lead + (
            "That file is a symbolic link, which Lisa never follows or deletes. Remove the "
            "link yourself"
        )
    return lead + (
        "Lisa could not remove it (it cannot change a folder it may not write to). Fix the "
        "folder's permissions and delete again, or delete that file yourself"
    )


class MultiFolderError(VaultError):
    """The live folder and the old one were both handled and at least one could not be.

    ``live_deleted`` is True when the history of the folder in use was removed (even if a
    leftover stayed), False when it is still on disk: callers use it to word what they say.
    """

    def __init__(self, message: str, live_deleted: bool) -> None:
        super().__init__(message)
        self.live_deleted = live_deleted


def _combined_error(
    live: Path,
    cleaned: list[Path],
    errors: list[tuple[Path, VaultError]],
    unreadable: list[tuple[Path, OSError]],
) -> VaultError:
    """One error for a delete that touched both default folders. Each folder is named with
    what happened to it; a history still present outranks a leftover."""
    parts: list[str] = []
    for folder, exc in errors:
        parts.append(
            f"{folder}: {exc}" if folder == live else f"{folder} could not be cleaned: {exc}"
        )
    for folder, os_exc in unreadable:
        parts.append(
            f"{folder} could not be read ({_why(os_exc)}), so it was not checked; "
            "it may hold an older Lisa history"
        )
    parts.extend(f"{folder} was cleaned: its Lisa files were deleted" for folder in cleaned)
    text = "; ".join(parts) + ". Fix the folder's permissions and run `lisa history delete` again"
    if not unreadable and all(isinstance(exc, PartialDeleteError) for _, exc in errors):
        return PartialDeleteError(text)
    # A partly failed live folder still had its history removed.
    live_deleted = live in cleaned or any(
        folder == live and isinstance(exc, PartialDeleteError) for folder, exc in errors
    )
    return MultiFolderError(text, live_deleted)


def _not_proven(
    paths: list[Path],
    proven: Mapping[str, str] | None,
    reasons: dict[str, str] | None = None,
    dir_fd: int | None = None,
) -> set[str]:
    """Names of the history files that a delete must leave alone: with ``proven`` given, all
    but those listed whose fingerprint is unchanged and that are regular files (not links, not
    a FIFO). Looked up by the exact name, so a name with a path in it matches nothing. This is
    an early filter; ``_wipe_proven`` checks again on the open file right before the wipe.
    If ``reasons`` is given it is filled with ``{name: reason}`` for each name kept."""
    if proven is None:
        return set()
    keep = set()
    for p in paths:
        try:
            regular = stat.S_ISREG(_lstat(p, dir_fd).st_mode)
        except OSError:
            regular = False
        if not regular or p.name not in proven:
            keep.add(p.name)
            reason = NOT_PROVEN
        elif file_fingerprint(p) != proven[p.name]:
            keep.add(p.name)
            reason = CHANGED
        else:
            continue
        if reasons is not None:
            reasons[p.name] = reason
    return keep


def _delete_in(
    directory: Path,
    proven: Mapping[str, str] | None = None,
    report: DeleteReport | None = None,
) -> bool:
    """Delete what is Lisa's in ``directory``. True only if something was really removed.

    The folder is opened once, never through a link, and every unlink and wipe below is done
    relative to that handle (see ``_DIR_FD``)."""
    report = report if report is not None else DeleteReport()
    try:
        if _is_link(directory):
            raise VaultLocationError(f"{directory} is a symbolic link; refusing to use it")
        dir_fd = _open_directory(directory)
        try:
            return _delete_in_open(directory, proven, report, dir_fd)
        finally:
            if dir_fd is not None:
                os.close(dir_fd)
    except OSError as exc:
        raise VaultError(f"cannot delete the history file: {_why(exc)}") from None


def _delete_in_open(
    directory: Path,
    proven: Mapping[str, str] | None,
    report: DeleteReport,
    dir_fd: int | None,
) -> bool:
    paths = [directory / FILE_NAME, directory / LEGACY_FILE_NAME]  # both, so none is left behind
    reasons: dict[str, str] = {}
    keep = _not_proven(paths, proven, reasons)
    for path in paths:
        if path.is_symlink() and path.name not in keep:
            raise VaultLocationError(f"{path} is a symbolic link; refusing to use it")
    owned = owned_files(directory)
    present = [p for p in owned if p.name in (FILE_NAME, LEGACY_FILE_NAME) and p.name not in keep]
    stale = [p for p in owned if p.name not in OWNED_FILE_NAMES]
    for p in paths:
        if p.name in keep and (p.exists() or p.is_symlink()):
            report.keep(p, reasons.get(p.name, NOT_PROVEN))
    if not present and not stale:
        return False
    problems: list[str] = []
    lock = directory / LOCK_NAME
    if lock.is_symlink() or (lock.exists() and not lock.is_file()):
        # An odd entry where the lock should be: the history must not survive it. With no
        # lock to hold, each file is still proven again on its open handle before the wipe.
        problems.append(f"{LOCK_NAME} is not a regular file; left in place")
        _delete_owned(present, stale, problems, proven=proven, report=report, dir_fd=dir_fd)
    else:
        with _locked(directory):
            _delete_owned(present, stale, problems, proven=proven, report=report, dir_fd=dir_fd)
        try:
            _remove_lock_and_directory(directory, dir_fd)
        except OSError as exc:
            problems.append(f"cannot remove {LOCK_NAME}: {_why(exc)}")
    keep |= {p.name for p in report.kept}
    if any((p.exists() or p.is_symlink()) and p.name not in keep for p in paths):
        raise VaultError(_still_there(problems))
    if problems:
        raise PartialDeleteError(
            "your history was deleted, but some other entries were left in place: "
            + "; ".join(problems)
        )
    return any(p.parent == directory for p in report.removed)
