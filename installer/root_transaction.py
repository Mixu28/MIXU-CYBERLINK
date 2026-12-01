"""MIXU CYBERLINK - Root transaction integration candidate."""

import os
import stat
import shutil
import importlib.util
import tempfile
import tarfile
import uuid

from pathlib import Path, PurePosixPath

BASE = Path(__file__).absolute().parent

VERSION = "opt/mixu-cyberlink/VERSION"
REGISTER = "var/lib/mixu-cyberlink/installed.sha256"

MAX_PACKAGE = 128 * 1024 * 1024
MAX_EXTRACTED = 256 * 1024 * 1024
MAX_FILES = 4096


def load_trusted_module(deployment, name):

    source = BASE / (name + ".py")

    deployment.trusted_file(source)

    spec = importlib.util.spec_from_file_location(
        name, source
    )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


def load_components(deployment):

    if os.geteuid() != 0:
        raise RuntimeError("Administrator rights required")

    deployment.trusted_file(Path(__file__).absolute())

    guard = load_trusted_module(
        deployment, "root_update_guard"
    )

    files = load_trusted_module(
        deployment, "file_transaction"
    )

    security = load_trusted_module(
        deployment, "update_security"
    )

    return guard, files, security


def begin_maintenance(guard, files):

    guard.require_root()
    guard.prepare_workspace()

    if (
        guard.MAINTENANCE.exists()
        or guard.MAINTENANCE.is_symlink()
    ):
        raise RuntimeError("Maintenance already active")

    files.atomic_write(
        guard.MAINTENANCE,
        b"CYBERLINK deployment in progress\n",
        0o644
    )


def end_maintenance(guard, files):

    guard.require_root()

    guard.trusted_file(guard.MAINTENANCE)

    guard.MAINTENANCE.unlink()

    files.sync_directory(guard.STATE)


def installed_state(deployment):

    deployment.trusted_file(deployment.MANIFEST)

    raw = deployment.MANIFEST.read_bytes()

    entries = deployment.parse_manifest(
        raw.decode("utf-8")
    )

    if VERSION not in entries:
        raise RuntimeError("Installed version missing")

    for relative, expected in entries.items():

        target = deployment.ROOT / relative

        deployment.trusted_file(target)

        data = target.read_bytes()

        if deployment.checksum(data) != expected:
            raise RuntimeError(
                f"Installed file modified: {relative}"
            )

        expected_mode = (
            0o755
            if relative in deployment.EXECUTABLES
            else 0o644
        )

        if stat.S_IMODE(
            target.stat().st_mode
        ) != expected_mode:
            raise RuntimeError(
                f"Installed permissions invalid: {relative}"
            )

    current = (
        deployment.ROOT / VERSION
    ).read_text().strip()

    entries[REGISTER] = deployment.checksum(raw)

    return current, entries


def create_transaction(deployment, guard, files, journal):

    class ProtectedTransaction(files.FileTransaction):

        def __init__(self):

            guard.require_root()

            self.root = deployment.ROOT
            self.base = guard.prepare_workspace()
            self.journal = journal

            if journal.exists() or journal.is_symlink():

                guard.trusted_directory(journal)

                if stat.S_IMODE(
                    journal.stat().st_mode
                ) != 0o700:
                    raise RuntimeError(
                        "Invalid journal permissions"
                    )

        def prepare(self, old, new, executables):

            super().prepare(old, new, executables)

            for directory, dirs, names in os.walk(
                self.journal, topdown=False
            ):

                files.sync_directory(Path(directory))

            files.sync_directory(self.base)
            files.sync_directory(guard.STATE)
            files.sync_directory(guard.STATE.parent)

        def target(self, relative):

            path = PurePosixPath(relative)

            if (
                path.is_absolute()
                or ".." in path.parts
                or str(path) != relative
                or not path.parts
            ):
                raise RuntimeError("Invalid target path")

            allowed = (
                relative == REGISTER
                or relative in deployment.ALLOWED
                or relative.startswith(
                    deployment.PREFIXES
                )
            )

            if not allowed:
                raise RuntimeError(
                    "Forbidden transaction target"
                )

            target = self.root / relative

            # Validate every existing parent directory.
            current = self.root

            for part in path.parts[:-1]:

                current = current / part

                if current.exists() or current.is_symlink():
                    guard.trusted_directory(current)

            if target.exists() or target.is_symlink():
                guard.trusted_file(target)

            return target

    return ProtectedTransaction()


def highest_version(guard, security, current):

    path = guard.HIGHEST_VERSION

    if path.exists() or path.is_symlink():

        guard.trusted_file(path, private=True)

        highest = path.read_text().strip()

        if (
            security.parse_version(highest)
            < security.parse_version(current)
        ):
            raise RuntimeError("Invalid version state")

        return highest

    security.parse_version(current)

    return current


def record_highest(guard, files, security, version):

    path = guard.HIGHEST_VERSION

    security.parse_version(version)

    if path.exists() or path.is_symlink():

        guard.trusted_file(path, private=True)

        previous = path.read_text().strip()

        if (
            security.parse_version(previous)
            >= security.parse_version(version)
        ):
            return

    files.atomic_write(
        path,
        (version + "\n").encode(),
        0o600
    )


def extract_package(deployment, package, destination):

    seen = set()
    total = 0

    with tarfile.open(package, "r:gz") as archive:

        for member in archive:

            relative = PurePosixPath(member.name)

            if (
                relative.is_absolute()
                or ".." in relative.parts
                or not relative.parts
                or str(relative) != member.name
            ):
                raise RuntimeError("Unsafe archive path")

            if relative in seen:
                raise RuntimeError("Duplicate archive path")

            seen.add(relative)

            if len(seen) > MAX_FILES:
                raise RuntimeError("Too many archive entries")

            if member.issparse():
                raise RuntimeError("Sparse archive rejected")

            if member.isdir():

                if relative.parts[0] != "rootfs":
                    raise RuntimeError(
                        "Unexpected archive directory"
                    )

                destination.joinpath(
                    *relative.parts
                ).mkdir(
                    parents=True,
                    exist_ok=True,
                    mode=0o700
                )

                continue

            if not member.isfile():
                raise RuntimeError("Unsafe archive type")

            name = relative.as_posix()

            if name == "MANIFEST.sha256":

                mode = 0o644

            elif name.startswith("rootfs/"):

                target_name = name.removeprefix("rootfs/")

                if not (
                    target_name in deployment.ALLOWED
                    or target_name.startswith(
                        deployment.PREFIXES
                    )
                ):
                    raise RuntimeError(
                        "Forbidden archive target"
                    )

                mode = (
                    0o755
                    if target_name in deployment.EXECUTABLES
                    else 0o644
                )

            else:
                raise RuntimeError("Unexpected archive file")

            total += member.size

            if total > MAX_EXTRACTED:
                raise RuntimeError("Archive too large")

            if member.mode & 0o7777 != mode:
                raise RuntimeError(
                    "Invalid archive file permissions"
                )

            target = destination.joinpath(*relative.parts)

            target.parent.mkdir(
                parents=True,
                exist_ok=True,
                mode=0o700
            )

            with archive.extractfile(member) as source:

                with target.open("xb") as output:
                    shutil.copyfileobj(source, output)

            target.chmod(mode)


def retire_journal(guard, files, journal):

    guard.trusted_directory(journal)

    retired = guard.WORKSPACE / (
        "retired-" + uuid.uuid4().hex
    )

    journal.rename(retired)

    files.sync_directory(guard.WORKSPACE)

    shutil.rmtree(retired)

    files.sync_directory(guard.WORKSPACE)


def finalize(deployment, guard, files, security):

    transaction = create_transaction(
        deployment, guard, files, guard.JOURNAL
    )

    state = transaction.read_state()

    if state["phase"] != "committed":
        raise RuntimeError("Transaction not committed")

    current, entries = installed_state(deployment)

    record_highest(
        guard, files, security, current
    )

    previous = guard.WORKSPACE / "previous"

    if previous.exists() or previous.is_symlink():

        guard.trusted_directory(previous)

        retire_journal(guard, files, previous)

    guard.JOURNAL.rename(previous)

    files.sync_directory(guard.WORKSPACE)

    print("[PASS] Update committed:", current)


def receive_with_timeout(
    transfer, stream, destination, seconds=120
):

    import signal

    def expired(signum, frame):
        raise TimeoutError("Update transfer timed out")

    previous = signal.getsignal(signal.SIGALRM)

    if signal.getitimer(signal.ITIMER_REAL) != (0.0, 0.0):
        raise RuntimeError("Unexpected active timer")

    signal.signal(signal.SIGALRM, expired)

    try:

        signal.setitimer(
            signal.ITIMER_REAL,
            seconds
        )

        return transfer.receive_update(
            stream,
            destination
        )

    finally:

        signal.setitimer(signal.ITIMER_REAL, 0)

        signal.signal(
            signal.SIGALRM,
            previous
        )


def update(deployment, stream):

    guard, files, security = load_components(deployment)

    with guard.deployment_lock():

        guard.prepare_workspace()
        guard.require_clean_transaction()

        current, old = installed_state(deployment)

        highest = highest_version(
            guard, security, current
        )

        public_key = guard.trusted_release_key()

        transfer = load_trusted_module(
            deployment, "update_transfer"
        )

        with tempfile.TemporaryDirectory(
            prefix="verified-",
            dir=guard.WORKSPACE
        ) as directory:

            stage = Path(directory)

            receive_with_timeout(
                transfer,
                stream,
                stage
            )

            result = security.verify_update(
                stage / "update.tar.gz",
                stage / "manifest.json",
                stage / "manifest.sig",
                highest,
                public_key=public_key
            )

            unpacked = stage / "package"
            unpacked.mkdir(mode=0o700)

            extract_package(
                deployment,
                stage / "update.tar.gz",
                unpacked
            )

            manifest, entries, payload, version = (
                deployment.read_package_payload(
                    unpacked,
                    expected_version=result["version"]
                )
            )

            payload[REGISTER] = manifest

            transaction = create_transaction(
                deployment, guard, files, guard.JOURNAL
            )

            begin_maintenance(guard, files)

            transaction.apply(
                old,
                payload,
                deployment.EXECUTABLES
            )

            finalize(
                deployment, guard, files, security
            )

            guard.refresh_update_status(
                deployment.PRODUCTION_UPDATES_ENABLED
            )
            end_maintenance(guard, files)


def rollback(deployment):

    guard, files, security = load_components(deployment)

    with guard.deployment_lock():

        guard.require_clean_transaction()

        current, entries = installed_state(deployment)

        highest = highest_version(
            guard, security, current
        )

        previous = guard.WORKSPACE / "previous"

        guard.trusted_directory(previous)

        transaction = create_transaction(
            deployment, guard, files, previous
        )

        state = transaction.read_state()

        if state["phase"] != "committed":
            raise RuntimeError("Rollback unavailable")

        record_highest(
            guard, files, security, highest
        )

        begin_maintenance(guard, files)

        state["phase"] = "rolling_back"
        transaction.write_state(state)

        previous.rename(guard.JOURNAL)
        files.sync_directory(guard.WORKSPACE)

        transaction.journal = guard.JOURNAL

        state["phase"] = "rolling_back"

        transaction.write_state(state)

        transaction.restore()

        restored, entries = installed_state(deployment)

        retire_journal(guard, files, guard.JOURNAL)

        files.sync_directory(guard.WORKSPACE)

        guard.refresh_update_status(
            deployment.PRODUCTION_UPDATES_ENABLED
        )
        end_maintenance(guard, files)

        print("[PASS] Rollback completed:", restored)


def recover(deployment):

    guard, files, security = load_components(deployment)

    with guard.deployment_lock():

        guard.prepare_workspace()

        maintenance = (
            guard.MAINTENANCE.exists()
            or guard.MAINTENANCE.is_symlink()
        )

        pending = (
            guard.JOURNAL.exists()
            or guard.JOURNAL.is_symlink()
        )

        previous = guard.WORKSPACE / "previous"

        if not maintenance and not pending:

            print("[PASS] No pending transaction")
            return

        if maintenance:

            guard.trusted_file(guard.MAINTENANCE)

        else:

            begin_maintenance(guard, files)

        if not pending:

            # Recover rollback intent recorded before rename.

            if previous.exists() or previous.is_symlink():

                tx = create_transaction(
                    deployment, guard, files, previous
                )

                guard.trusted_file(
                    previous / "state.json",
                    private=True
                )

                state = tx.read_state()

                if state["phase"] == "rolling_back":

                    previous.rename(guard.JOURNAL)

                    files.sync_directory(
                        guard.WORKSPACE
                    )

                    pending = True

            if not pending:

                current, entries = installed_state(
                    deployment
                )

                highest_version(
                    guard, security, current
                )

                guard.refresh_update_status(
                    deployment.PRODUCTION_UPDATES_ENABLED
                )
                end_maintenance(guard, files)

                print("[PASS] Clean installation:", current)
                return

        transaction = create_transaction(
            deployment, guard, files, guard.JOURNAL
        )

        state_path = guard.JOURNAL / "state.json"

        if not state_path.exists() and not state_path.is_symlink():

            # Journal preparation was interrupted.
            # Remove it only if installed files still validate.

            current, entries = installed_state(
                deployment
            )

            highest_version(
                guard, security, current
            )

            retire_journal(guard, files, guard.JOURNAL)

            files.sync_directory(
                guard.WORKSPACE
            )

            guard.refresh_update_status(
                deployment.PRODUCTION_UPDATES_ENABLED
            )
            end_maintenance(guard, files)

            print("[PASS] Incomplete preparation removed")
            return

        guard.trusted_file(
            state_path,
            private=True
        )

        state = transaction.read_state()
        phase = state["phase"]

        if phase == "committed":

            finalize(
                deployment, guard, files, security
            )

        elif phase in (
            "prepared",
            "applying",
            "rolling_back",
            "restored"
        ):

            transaction.restore()

            current, entries = installed_state(
                deployment
            )

            highest_version(
                guard, security, current
            )

            retire_journal(guard, files, guard.JOURNAL)

            files.sync_directory(
                guard.WORKSPACE
            )

            print("[PASS] Recovery completed:", current)

        else:

            raise RuntimeError(
                "Unknown transaction phase"
            )

        guard.refresh_update_status(
            deployment.PRODUCTION_UPDATES_ENABLED
        )
        end_maintenance(guard, files)
