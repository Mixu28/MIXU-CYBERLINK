"""MIXU CYBERLINK - Administrative update client."""

import subprocess
import tempfile
import shutil
import os

from pathlib import Path

from core.update_handover import verify_staged_update
from core.update_transfer import send_update
from core.update_security import TRUSTED_KEY


PRODUCTION_CLIENT_ENABLED = True

DEPLOYMENT_ENGINE = Path(
    "/var/lib/mixu-cyberlink-deployment/"
    "system-deployment.py"
)

INSTALLED_VERSION = Path(
    "/opt/mixu-cyberlink/VERSION"
)

SUDO = "/usr/bin/sudo"
PYTHON = "/usr/bin/python3"


class ClientError(RuntimeError):
    pass


def require_enabled():

    if not PRODUCTION_CLIENT_ENABLED:
        raise ClientError("production_client_locked")

    if os.geteuid() == 0:
        raise ClientError("normal_user_required")


def installed_version():

    return INSTALLED_VERSION.read_text(
        encoding="utf-8"
    ).strip()


def administrative_command(action):

    if action not in (
        "update",
        "rollback",
        "recover"
    ):
        raise ClientError("invalid_action")

    return [
        SUDO,
        "-n",
        PYTHON,
        "-I",
        str(DEPLOYMENT_ENGINE),
        action
    ]


def authorize():

    subprocess.run(
        [SUDO, "-v"],
        check=True
    )


def install_update(directory, confirmed=False):

    require_enabled()

    if confirmed is not True:
        raise ClientError("confirmation_required")

    directory = Path(directory)

    result = verify_staged_update(
        directory,
        installed_version(),
        public_key=TRUSTED_KEY
    )

    expected_version = result["version"]

    with tempfile.TemporaryFile(mode="w+b") as stream:

        send_update(
            directory,
            stream
        )

        stream.seek(0)

        authorize()

        subprocess.run(
            administrative_command("update"),
            stdin=stream,
            check=True
        )

    if installed_version() != expected_version:

        raise ClientError(
            "installed_version_mismatch"
        )

    shutil.rmtree(directory)

    return expected_version


def rollback_update(confirmed=False):

    require_enabled()

    if confirmed is not True:
        raise ClientError("confirmation_required")

    authorize()

    subprocess.run(
        administrative_command("rollback"),
        check=True
    )

    return installed_version()


def recover_update(confirmed=False):

    require_enabled()

    if confirmed is not True:
        raise ClientError("confirmation_required")

    authorize()

    subprocess.run(
        administrative_command("recover"),
        check=True
    )

    return installed_version()


def read_update_status():

    import json
    import stat

    unavailable = {
        "installation_available": False,
        "rollback_available": False
    }

    state = Path("/var/lib/mixu-cyberlink")
    status_file = state / "update-status.json"

    try:

        for directory in (
            Path("/var"),
            Path("/var/lib"),
            state
        ):

            info = directory.lstat()

            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid != 0
                or info.st_mode & 0o022
            ):
                return unavailable

        if os.path.lexists(
            state / "maintenance-required"
        ):
            return unavailable

        info = status_file.lstat()

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o644
            or info.st_size > 4096
        ):
            return unavailable

        data = json.loads(
            status_file.read_text(encoding="utf-8")
        )

        if not isinstance(data, dict):
            return unavailable

        if data.get("schema") != 1:
            return unavailable

        return {
            "installation_available":
                data.get("installation_available") is True,
            "rollback_available":
                data.get("rollback_available") is True
        }

    except (OSError, ValueError):
        return unavailable


def installation_ready(directory):

    if not PRODUCTION_CLIENT_ENABLED:
        return False

    if not directory:
        return False

    if not TRUSTED_KEY.is_file():
        return False

    if not INSTALLED_VERSION.is_file():
        return False

    return read_update_status()[
        "installation_available"
    ]


def rollback_ready():

    if not PRODUCTION_CLIENT_ENABLED:
        return False

    return read_update_status()[
        "rollback_available"
    ]


def main():

    import argparse

    parser = argparse.ArgumentParser(
        description="MIXU CYBERLINK Update Client"
    )

    parser.add_argument(
        "action",
        choices=("update", "rollback", "recover")
    )

    parser.add_argument(
        "--directory",
        type=Path
    )

    parser.add_argument(
        "--confirmed",
        action="store_true"
    )

    args = parser.parse_args()

    try:

        if args.action == "update":

            if args.directory is None:
                parser.error("--directory required")

            version = install_update(
                args.directory,
                confirmed=args.confirmed
            )

        elif args.action == "rollback":

            version = rollback_update(
                confirmed=args.confirmed
            )

        else:

            version = recover_update(
                confirmed=args.confirmed
            )

        print("[PASS] Installed version:", version)

        return 0

    except Exception as error:

        print("[ERROR]", error)

        return 1


if __name__ == "__main__":

    raise SystemExit(main())
