"""MIXU CYBERLINK - Operation Lock."""

import os
import stat
import fcntl

from pathlib import Path
from contextlib import contextmanager


@contextmanager
def operation_lock(directory, owner_uid):

    directory = Path(directory)

    info = directory.lstat()

    if not stat.S_ISDIR(info.st_mode):
        raise RuntimeError("Invalid lock directory")

    if info.st_uid != owner_uid:
        raise RuntimeError("Invalid directory owner")

    if info.st_mode & 0o022:
        raise RuntimeError("Unsafe directory permissions")

    path = directory / ".operation.lock"

    fd = os.open(
        path,
        os.O_CREAT | os.O_RDWR
        | os.O_NOFOLLOW
        | os.O_NONBLOCK,
        0o600
    )

    try:

        info = os.fstat(fd)

        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("Invalid lock file")

        if info.st_uid != owner_uid:
            raise RuntimeError("Invalid lock owner")

        if info.st_mode & 0o077:
            raise RuntimeError("Unsafe lock permissions")

        if info.st_nlink != 1:
            raise RuntimeError("Invalid lock link count")

        try:

            fcntl.flock(
                fd,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        except BlockingIOError:

            raise RuntimeError(
                "Another adapter operation is active"
            )

        yield

    finally:

        os.close(fd)
