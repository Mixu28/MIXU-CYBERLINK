"""MIXU CYBERLINK - Trusted Configuration Guard."""

import os
import stat
from pathlib import Path


def check_trusted_directory(path, owner_uid=0):

    path = Path(path)

    if not path.is_absolute():
        raise RuntimeError("Absolute path required")

    if ".." in path.parts:
        raise RuntimeError("Invalid directory path")

    for entry in reversed((path, *path.parents)):

        info = entry.lstat()

        if not stat.S_ISDIR(info.st_mode):
            raise RuntimeError("Invalid directory: " + str(entry))

        if info.st_uid != owner_uid:
            raise RuntimeError("Unexpected directory owner")

        if info.st_mode & 0o022:
            raise RuntimeError("Unsafe directory permissions")


def read_trusted_config(path, owner_uid=0):

    path = Path(path)

    check_trusted_directory(path.parent, owner_uid)

    fd = os.open(
        path,
        os.O_RDONLY | os.O_NOFOLLOW
        | os.O_NONBLOCK | os.O_CLOEXEC
    )

    try:

        info = os.fstat(fd)

        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("Invalid configuration file")

        if info.st_uid != owner_uid:
            raise RuntimeError("Unexpected configuration owner")

        if info.st_mode & 0o022:
            raise RuntimeError("Unsafe configuration permissions")

        if info.st_nlink != 1:
            raise RuntimeError("Invalid configuration link count")

        if info.st_size > 65536:
            raise RuntimeError("Configuration too large")

        with os.fdopen(
            fd, "r", encoding="utf-8", closefd=False
        ) as handle:

            content = handle.read(65537)

        if len(content) > 65536:
            raise RuntimeError("Configuration too large")

        return content

    finally:

        os.close(fd)
