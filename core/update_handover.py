"""MIXU CYBERLINK - Verified update handover."""

import os
import stat

from pathlib import Path

from core.update_download import (
    FILES,
    pending_download_directory
)

from core.update_security import (
    TRUSTED_KEY,
    verify_update,
    SecurityError
)


def validate_staged_directory(directory):

    base = pending_download_directory()

    directory = Path(directory)

    if directory.parent != base:
        raise SecurityError("invalid_staging_location")

    if not directory.name.startswith("verified-"):
        raise SecurityError("invalid_staging_name")

    info = directory.lstat()

    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise SecurityError("unsafe_staging_directory")

    expected = {name for name, limit in FILES}

    actual = {
        file.name
        for file in directory.iterdir()
    }

    if actual != expected:
        raise SecurityError("invalid_staging_contents")

    for name, limit in FILES:

        path = directory / name
        info = path.lstat()

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise SecurityError("unsafe_staging_file")

        if not 0 < info.st_size <= limit:
            raise SecurityError("invalid_staging_size")

    return directory


def verify_staged_update(
    directory,
    current_version,
    public_key=TRUSTED_KEY
):

    directory = validate_staged_directory(directory)

    result = verify_update(
        directory / "update.tar.gz",
        directory / "manifest.json",
        directory / "manifest.sig",
        current_version,
        public_key=public_key
    )

    result["staged_directory"] = str(directory)
    result["installation_available"] = False

    return result
