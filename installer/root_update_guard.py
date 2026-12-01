"""MIXU CYBERLINK - Privileged update security guard."""

import os
import stat
import fcntl

from pathlib import Path
from contextlib import contextmanager

STATE = Path("/var/lib/mixu-cyberlink")
WORKSPACE = STATE / "updates"
JOURNAL = WORKSPACE / "journal"
HIGHEST_VERSION = WORKSPACE / "highest-version"

TRUSTED_KEY = Path(
    "/etc/mixu-cyberlink/release-public.pem"
)

LOCK = STATE / "deployment.lock"
MAINTENANCE = STATE / "maintenance-required"


def require_root():

    if os.geteuid() != 0:
        raise RuntimeError("Administrator rights required")


def trusted_directory(path, create=False, mode=0o700):

    require_root()

    path = Path(path)

    if not path.is_absolute() or ".." in path.parts:
        raise RuntimeError("Invalid directory path")

    current = Path("/")

    for part in path.parts[1:]:

        current = current / part

        try:
            info = current.lstat()

        except FileNotFoundError:

            if not create:
                raise

            current.mkdir(mode=mode)
            info = current.lstat()

        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
        ):
            raise RuntimeError(
                f"Untrusted directory: {current}"
            )

    return path


def trusted_file(path, private=False):

    require_root()

    path = Path(path)

    trusted_directory(path.parent)

    info = path.lstat()

    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_nlink != 1
        or info.st_mode & 0o022
    ):
        raise RuntimeError(
            f"Untrusted file: {path}"
        )

    if private and stat.S_IMODE(info.st_mode) != 0o600:
        raise RuntimeError(
            f"Invalid private file permissions: {path}"
        )

    return path


def prepare_workspace():

    require_root()

    trusted_directory(STATE, create=True, mode=0o755)
    trusted_directory(WORKSPACE, create=True)

    if stat.S_IMODE(
        WORKSPACE.stat().st_mode
    ) != 0o700:
        raise RuntimeError(
            "Update workspace must have mode 0700"
        )

    return WORKSPACE


def trusted_release_key():

    key = trusted_file(TRUSTED_KEY)

    if not 0 < key.stat().st_size <= 4096:
        raise RuntimeError("Invalid release key size")

    return key


@contextmanager
def deployment_lock():

    require_root()

    trusted_directory(STATE, create=True, mode=0o755)

    fd = os.open(
        LOCK,
        os.O_CREAT
        | os.O_RDWR
        | os.O_NOFOLLOW
        | os.O_CLOEXEC
        | os.O_NONBLOCK,
        0o644
    )

    try:

        info = os.fstat(fd)

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o644
        ):
            raise RuntimeError("Untrusted deployment lock")

        try:

            fcntl.flock(
                fd,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        except BlockingIOError:

            raise RuntimeError(
                "Another deployment is running"
            )

        yield

    finally:

        os.close(fd)


def require_clean_transaction():

    require_root()

    if MAINTENANCE.exists() or MAINTENANCE.is_symlink():
        raise RuntimeError("Deployment recovery required")

    if WORKSPACE.exists() or WORKSPACE.is_symlink():

        trusted_directory(WORKSPACE)

        if JOURNAL.exists() or JOURNAL.is_symlink():

            raise RuntimeError(
                "Existing update journal requires recovery"
            )


def security_status():

    require_root()

    trusted_directory(STATE)

    try:

        trusted_release_key()
        key_ready = True

    except (OSError, RuntimeError):

        key_ready = False

    return {
        "root": True,
        "trusted_key_ready": key_ready,
        "workspace": str(WORKSPACE),
        "journal_present": (
            JOURNAL.exists() or JOURNAL.is_symlink()
        ),
        "installation_available": False
    }


def publish_update_status(
    installation_available=False,
    rollback_available=False
):

    import json
    import tempfile

    require_root()
    trusted_directory(STATE)

    target = STATE / "update-status.json"

    status = {
        "schema": 1,
        "installation_available": (
            installation_available is True
        ),
        "rollback_available": (
            rollback_available is True
        )
    }

    fd, temporary = tempfile.mkstemp(
        prefix=".update-status-",
        dir=STATE
    )

    try:

        with os.fdopen(fd, "w", encoding="utf-8") as stream:

            os.fchmod(stream.fileno(), 0o644)

            json.dump(status, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary, target)

        directory = os.open(
            STATE,
            os.O_DIRECTORY
        )

        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    finally:

        if os.path.exists(temporary):
            os.unlink(temporary)

    return status


def refresh_update_status(enabled):

    import json

    require_root()

    available = False
    rollback = False

    try:

        if enabled is True:

            trusted_release_key()

            trusted_file(
                STATE / "installed.sha256"
            )

            available = True

            previous = WORKSPACE / "previous"

            if previous.exists() or previous.is_symlink():

                trusted_directory(previous)

                state_file = trusted_file(
                    previous / "state.json",
                    private=True
                )

                if state_file.stat().st_size > 4194304:
                    raise RuntimeError("Invalid rollback state")

                data = json.loads(
                    state_file.read_text(encoding="utf-8")
                )

                rollback = (
                    isinstance(data, dict)
                    and data.get("phase") == "committed"
                )

    except (OSError, RuntimeError, ValueError):

        available = False
        rollback = False

    return publish_update_status(
        available,
        rollback
    )
