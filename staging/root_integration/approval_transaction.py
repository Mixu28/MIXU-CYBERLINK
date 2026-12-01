"""MIXU CYBERLINK - Approval Transaction Candidate."""

import os
import stat
import fcntl
from pathlib import Path

from .config_guard import (
    check_trusted_directory,
    read_trusted_config
)

from .approval_guard import (
    parse_approvals,
    update_approvals,
    write_test_config
)


def check_path(path, owner_uid):

    info = path.lstat()

    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError("Not a regular file")

    if info.st_uid != owner_uid:
        raise RuntimeError("Unexpected file owner")

    if info.st_mode & 0o022:
        raise RuntimeError("Unsafe file permissions")

    if info.st_nlink != 1:
        raise RuntimeError("Hardlinked file rejected")


def check_directory(path, owner_uid):

    info = path.lstat()

    if not stat.S_ISDIR(info.st_mode):
        raise RuntimeError("Invalid directory")

    if info.st_uid != owner_uid:
        raise RuntimeError("Unexpected directory owner")

    if info.st_mode & 0o022:
        raise RuntimeError("Unsafe directory permissions")


def transaction(path, usb_id, action, owner_uid):

    path = Path(path)

    check_directory(path.parent, owner_uid)

    if owner_uid == 0:
        check_trusted_directory(path.parent, 0)

    lock = path.parent / ".approval.lock"

    fd = os.open(
        lock,
        os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW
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
            raise RuntimeError("Hardlinked lock rejected")

        fcntl.flock(
            fd,
            fcntl.LOCK_EX | fcntl.LOCK_NB
        )

        check_path(path, owner_uid)

        if owner_uid == 0:
            content = read_trusted_config(path, 0)
        else:
            content = path.read_text(encoding="utf-8")

        current = parse_approvals(content)

        updated = update_approvals(
            current, usb_id, action
        )

        if updated != current:

            write_test_config(path, updated)

            check_path(path, owner_uid)

        return updated

    finally:

        os.close(fd)


def coordinated_transaction(
    path,
    usb_id,
    action,
    owner_uid,
    operation_directory,
    validate
):

    from .operation_lock import operation_lock

    if owner_uid == 0:
        check_trusted_directory(
            operation_directory, 0
        )

    with operation_lock(
        operation_directory, owner_uid
    ):

        if validate() is not True:
            raise RuntimeError(
                "Approval validation failed"
            )

        return transaction(
            path,
            usb_id,
            action,
            owner_uid
        )
