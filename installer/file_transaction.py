"""MIXU CYBERLINK - File transaction development engine."""

import os
import json
import shutil
import stat
import tempfile
import hashlib

from pathlib import Path, PurePosixPath


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sync_directory(path):

    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)

    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path, data, mode=0o644):

    path.parent.mkdir(parents=True, exist_ok=True)

    fd, name = tempfile.mkstemp(
        prefix=".transaction-",
        dir=path.parent
    )

    temporary = Path(name)

    try:

        with os.fdopen(fd, "wb") as output:

            os.fchmod(output.fileno(), mode)

            output.write(data)
            output.flush()
            os.fsync(output.fileno())

        os.replace(temporary, path)

        sync_directory(path.parent)

    finally:

        temporary.unlink(missing_ok=True)


class FileTransaction:

    def __init__(self, base):

        if os.geteuid() == 0:
            raise RuntimeError("Root execution disabled")

        self.base = Path(base).resolve()

        temp = Path(tempfile.gettempdir()).resolve()

        self.base.relative_to(temp)

        if self.base == temp:
            raise RuntimeError("Invalid test directory")

        self.root = self.base / "rootfs"
        self.journal = self.base / "journal"

        self.root.mkdir(parents=True, exist_ok=True)

    def target(self, relative):

        path = PurePosixPath(relative)

        if (
            path.is_absolute()
            or ".." in path.parts
            or not path.parts
            or str(path) != relative
        ):
            raise RuntimeError("Invalid transaction path")

        current = self.root

        for part in path.parts:

            current = current / part

            if current.is_symlink():
                raise RuntimeError("Symbolic link rejected")

        return current

    def prepare(self, old, new, executables):

        if self.journal.exists():
            raise RuntimeError("Existing transaction")

        records = {}

        for relative in sorted(set(old) | set(new)):

            target = self.target(relative)

            if relative in old:

                if not target.is_file():
                    raise RuntimeError("Installed file missing")

                original = target.read_bytes()

                if digest(original) != old[relative]:
                    raise RuntimeError("Installed file modified")

                mode = stat.S_IMODE(target.stat().st_mode)

            else:

                if target.exists():
                    raise RuntimeError("Foreign file conflict")

                original = None
                mode = None

            records[relative] = {
                "existed": original is not None,
                "mode": mode
            }

        self.journal.mkdir(mode=0o700)

        try:

            for relative, record in records.items():

                if record["existed"]:

                    data = self.target(relative).read_bytes()

                    if digest(data) != old[relative]:
                        raise RuntimeError("Installed file modified")

                    backup = self.journal / "original" / relative

                    atomic_write(backup, data, 0o600)

                    record["sha256"] = digest(data)

            state = {
                "phase": "prepared",
                "files": records
            }

            self.write_state(state)

        except Exception:

            shutil.rmtree(self.journal)
            raise

    def write_state(self, state):

        atomic_write(
            self.journal / "state.json",
            json.dumps(state, indent=2).encode(),
            0o600
        )

    def read_state(self):

        return json.loads(
            (self.journal / "state.json").read_text()
        )

    def restore(self):

        state = self.read_state()

        # Verify all restoration files before writing.
        for relative, record in state["files"].items():

            self.target(relative)

            if record["existed"]:

                backup = self.journal / "original" / relative

                if digest(backup.read_bytes()) != record["sha256"]:
                    raise RuntimeError("Recovery checksum mismatch")

        for relative, record in state["files"].items():

            target = self.target(relative)

            if record["existed"]:

                backup = self.journal / "original" / relative

                atomic_write(
                    target,
                    backup.read_bytes(),
                    record["mode"]
                )

            elif target.exists():

                target.unlink()
                sync_directory(target.parent)

        state["phase"] = "restored"

        self.write_state(state)

    def apply(self, old, payload, executables, fail_after=None):

        self.prepare(old, payload, executables)

        state = self.read_state()
        state["phase"] = "applying"
        self.write_state(state)

        count = 0

        try:

            for relative, data in sorted(payload.items()):

                mode = (
                    0o755 if relative in executables
                    else 0o644
                )

                atomic_write(
                    self.target(relative),
                    data,
                    mode
                )

                count += 1

                if fail_after == count:
                    raise RuntimeError("Simulated interruption")

            for relative in sorted(set(old) - set(payload)):

                target = self.target(relative)

                target.unlink()
                sync_directory(target.parent)

            for relative, data in payload.items():

                if digest(self.target(relative).read_bytes()) != digest(data):
                    raise RuntimeError("Final verification failed")

            state["phase"] = "committed"
            self.write_state(state)

        except Exception:

            self.restore()
            raise
