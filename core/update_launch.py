"""MIXU CYBERLINK - Administrative terminal launcher."""

import os
import sys
import time
import shutil
import argparse
import subprocess

from pathlib import Path

APP_ROOT = Path("/opt/mixu-cyberlink")
PYTHON = "/usr/bin/python3"


def terminal_command(action, directory=None):

    if action not in (
        "update",
        "rollback",
        "recover"
    ):
        raise ValueError("Invalid update action")

    terminal = shutil.which("konsole")

    if terminal is None:
        raise RuntimeError("KDE Konsole unavailable")

    command = [
        terminal,
        "--separate",
        "--hold",
        "-e",
        PYTHON,
        "-m",
        "core.update_launch",
        "--wait-pid",
        str(os.getpid()),
        action
    ]

    if action == "update":

        if directory is None:
            raise ValueError("Update directory required")

        command.extend([
            "--directory",
            str(directory)
        ])

    return command


def launch(action, directory=None):

    return subprocess.Popen(
        terminal_command(action, directory),
        cwd=APP_ROOT,
        start_new_session=True,
        close_fds=True
    )


def wait_for_exit(pid, timeout=30):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        try:
            os.kill(pid, 0)

        except ProcessLookupError:
            return

        time.sleep(0.25)

    raise RuntimeError(
        "CYBERLINK process has not exited"
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--wait-pid",
        type=int,
        required=True
    )

    parser.add_argument(
        "action",
        choices=("update", "rollback", "recover")
    )

    parser.add_argument(
        "--directory",
        type=Path
    )

    args = parser.parse_args()

    if args.wait_pid <= 1:
        parser.error("Invalid process ID")

    print("MIXU CYBERLINK - UPDATE CENTER")

    wait_for_exit(args.wait_pid)

    command = [
        PYTHON,
        "-m",
        "core.update_client",
        args.action,
        "--confirmed"
    ]

    if args.action == "update":

        if args.directory is None:
            parser.error("Update directory required")

        command.extend([
            "--directory",
            str(args.directory)
        ])

    return subprocess.run(
        command,
        cwd=APP_ROOT
    ).returncode


if __name__ == "__main__":

    raise SystemExit(main())
