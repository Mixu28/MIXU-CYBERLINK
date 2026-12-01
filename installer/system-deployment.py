"""MIXU CYBERLINK - System deployment engine."""

import os
import stat
import hashlib
import tempfile
import sys
import re
from pathlib import Path, PurePosixPath

ROOT = Path("/")
MANIFEST = Path(
    "/var/lib/mixu-cyberlink/installed.sha256"
)
CONFIG = Path("/etc/mixu-wifi-v3/approved-usb")

EXECUTABLES = {
    "usr/local/bin/mixu-cyberlink",
    "usr/local/bin/mixu-cyberlink-control",
    "usr/local/bin/mixu-wifi-v3-control",
    "opt/mixu-cyberlink/desktop/launch-cyberlink.sh"
}

ALLOWED = EXECUTABLES | {
    "usr/share/applications/org.mixu.cyberlink.desktop"
}

PREFIXES = (
    "opt/mixu-cyberlink/",
    "usr/local/lib/mixu-cyberlink/root_engine/"
)


def trusted_directory(path, create=False):

    current = Path("/")

    for part in path.parts[1:]:

        current = current / part

        if create and not current.exists():
            current.mkdir(mode=0o755, exist_ok=True)

        info = current.lstat()

        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
        ):
            raise RuntimeError(
                f"Untrusted directory: {current}"
            )


def trusted_file(path):

    trusted_directory(path.parent)

    info = path.lstat()

    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_mode & 0o022
        or info.st_nlink != 1
    ):
        raise RuntimeError(
            f"Untrusted file: {path}"
        )


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def parse_manifest(text):

    entries = {}

    for line in text.splitlines():

        digest, relative = line.split("  ", 1)
        path = PurePosixPath(relative)

        if (
            not re.fullmatch(r"[a-f0-9]{64}", digest)
            or path.is_absolute()
            or ".." in path.parts
            or str(path) != relative
            or relative in entries
        ):
            raise RuntimeError("Invalid manifest entry")

        if not (
            relative in ALLOWED
            or relative.startswith(PREFIXES)
        ):
            raise RuntimeError(
                f"Forbidden target: {relative}"
            )

        entries[relative] = digest

    if not entries:
        raise RuntimeError("Empty manifest")

    return entries


def atomic_create(path, data, mode):

    trusted_directory(path.parent, create=True)

    fd, name = tempfile.mkstemp(
        prefix=".cyberlink-",
        dir=path.parent
    )

    temporary = Path(name)

    try:
        with os.fdopen(fd, "wb") as output:

            os.fchmod(output.fileno(), mode)

            output.write(data)
            output.flush()
            os.fsync(output.fileno())

        # Refuse overwriting an existing destination.
        os.link(temporary, path)

    finally:
        temporary.unlink(missing_ok=True)


def read_package_payload(package, expected_version=None):

    package = Path(package)
    root = package / "rootfs"
    manifest = package / "MANIFEST.sha256"

    if root.is_symlink() or not root.is_dir():
        raise RuntimeError("Invalid package root")

    if manifest.is_symlink() or not manifest.is_file():
        raise RuntimeError("Invalid package manifest")

    manifest_data = manifest.read_bytes()

    entries = parse_manifest(
        manifest_data.decode("utf-8")
    )

    required = ALLOWED | {
        "opt/mixu-cyberlink/main.py",
        "opt/mixu-cyberlink/VERSION",
        "usr/local/lib/mixu-cyberlink/root_engine/dispatch.py"
    }

    if not required.issubset(entries):
        raise RuntimeError("Required components missing")

    payload = {}

    for source in root.rglob("*"):

        info = source.lstat()

        if stat.S_ISDIR(info.st_mode):
            continue

        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("Invalid package file")

        relative = source.relative_to(root).as_posix()

        if relative not in entries:
            raise RuntimeError("Unexpected package file")

        data = source.read_bytes()

        if checksum(data) != entries[relative]:
            raise RuntimeError("Package checksum mismatch")

        expected_mode = (
            0o755 if relative in EXECUTABLES
            else 0o644
        )

        if stat.S_IMODE(info.st_mode) != expected_mode:
            raise RuntimeError("Invalid package permissions")

        payload[relative] = data

    if set(payload) != set(entries):
        raise RuntimeError("Incomplete package")

    version = payload[
        "opt/mixu-cyberlink/VERSION"
    ].decode("utf-8").strip()

    if not re.fullmatch(
        r"[0-9]{1,6}[.][0-9]{1,6}[.][0-9]{1,6}",
        version
    ):
        raise RuntimeError("Invalid package version")

    if (
        expected_version is not None
        and version != expected_version
    ):
        raise RuntimeError("Package version mismatch")

    return manifest_data, entries, payload, version


def install_release_key(package, created):

    import subprocess

    source = package.parent / "release-public.pem"

    target = ROOT / "etc/mixu-cyberlink/release-public.pem"

    trusted_file(source)

    data = source.read_bytes()

    if not 0 < len(data) <= 4096:
        raise RuntimeError("Invalid public key size")

    result = subprocess.run(
        [
            "/usr/bin/openssl", "pkey",
            "-pubin", "-in", str(source),
            "-outform", "DER"
        ],
        capture_output=True,
        check=True,
        timeout=10
    )

    prefix = bytes.fromhex("302a300506032b6570032100")

    if (
        len(result.stdout) != 44
        or not result.stdout.startswith(prefix)
    ):
        raise RuntimeError("Expected Ed25519 public key")

    if target.exists() or target.is_symlink():

        trusted_file(target)

        if target.read_bytes() != data:
            raise RuntimeError("Release key conflict")

        if stat.S_IMODE(target.stat().st_mode) != 0o644:
            raise RuntimeError("Invalid key permissions")

    else:

        atomic_create(target, data, 0o644)
        created.append(target)

    print("[PASS] Trusted release key installed")


def install(package, adopt=False):

    if MANIFEST.exists() or MANIFEST.is_symlink():
        raise RuntimeError(
            "Installation already registered"
        )

    manifest_data, entries, payload, version = (
        read_package_payload(package)
    )

    reused = []

    for relative, digest in entries.items():

        target = ROOT / relative

        if target.exists() or target.is_symlink():

            trusted_file(target)

            expected_mode = (
                0o755 if relative in EXECUTABLES
                else 0o644
            )

            if (
                checksum(target.read_bytes()) != digest
                or stat.S_IMODE(
                    target.stat().st_mode
                ) != expected_mode
            ):
                raise RuntimeError(
                    f"Existing file conflict: {target}"
                )

            reused.append(relative)

    if reused and not adopt:
        raise RuntimeError(
            "Existing components require explicit adoption"
        )

    created = []

    try:

        for relative, data in payload.items():

            if relative in reused:
                continue

            target = ROOT / relative

            mode = (
                0o755 if relative in EXECUTABLES
                else 0o644
            )

            atomic_create(target, data, mode)
            created.append(target)

        trusted_directory(CONFIG.parent, create=True)

        if CONFIG.exists() or CONFIG.is_symlink():
            trusted_file(CONFIG)
            print("[PASS] Existing USB approvals preserved")
        else:
            atomic_create(CONFIG, b"", 0o644)
            created.append(CONFIG)
            print("[PASS] Empty USB approval list created")

        install_release_key(package, created)

        atomic_create(MANIFEST, manifest_data, 0o644)
        created.append(MANIFEST)

    except Exception:

        for path in reversed(created):
            path.unlink(missing_ok=True)

        raise

    print("[PASS] Managed files:", len(entries))
    print("[PASS] Adopted files:", len(reused))
    print("[PASS] Installation registered")


def uninstall():

    trusted_file(MANIFEST)

    entries = parse_manifest(
        MANIFEST.read_text(encoding="utf-8")
    )

    targets = []

    for relative, digest in entries.items():

        target = ROOT / relative

        if not target.exists() and not target.is_symlink():
            continue

        trusted_file(target)

        if checksum(target.read_bytes()) != digest:
            raise RuntimeError(
                f"Modified file: {target}"
            )

        targets.append(target)

    for target in targets:
        target.unlink()

    MANIFEST.unlink()

    print("[PASS] Removed files:", len(targets))
    print("[PASS] User data preserved")
    print("[PASS] USB approvals preserved")
    print("[PASS] System dependencies preserved")


def load_update_guard():

    import importlib.util

    source = (
        Path(__file__).absolute().parent
        / "root_update_guard.py"
    )

    trusted_file(source)

    spec = importlib.util.spec_from_file_location(
        "root_update_guard",
        source
    )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


# Release gate: enable only after production validation.
PRODUCTION_UPDATES_ENABLED = True


def load_root_transaction():

    import importlib.util

    source = (
        Path(__file__).absolute().parent
        / "root_transaction.py"
    )

    trusted_file(source)

    spec = importlib.util.spec_from_file_location(
        "root_transaction",
        source
    )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


def run_update_operation(action):

    if os.geteuid() != 0:
        raise RuntimeError("Administrator rights required")

    if action not in ("update", "rollback", "recover"):
        raise RuntimeError("Invalid update operation")

    if not PRODUCTION_UPDATES_ENABLED:
        raise RuntimeError("Production updates not enabled")

    module = load_root_transaction()

    operation = {
        "update": module.update,
        "rollback": module.rollback,
        "recover": module.recover
    }[action]

    if action == "update":

        operation(
            sys.modules[__name__],
            sys.stdin.buffer
        )

    else:

        operation(sys.modules[__name__])


if __name__ == "__main__":

    try:

        if os.geteuid() != 0:
            raise RuntimeError(
                "Administrator rights required"
            )

        script = Path(__file__).absolute()
        trusted_file(script)

        os.umask(0o022)

        args = sys.argv[1:]

        if len(args) == 1 and args[0] in (
            "update", "rollback", "recover"
        ):

            run_update_operation(args[0])

        elif args == ["uninstall"]:

            guard = load_update_guard()

            with guard.deployment_lock():

                guard.require_clean_transaction()
                guard.publish_update_status(False, False)
                uninstall()

        elif (
            len(args) in (2, 3)
            and args[0] == "install"
        ):

            adopt = len(args) == 3

            if adopt and args[2] != "--adopt-existing":
                raise RuntimeError("Invalid arguments")

            package = Path(args[1]).absolute()

            trusted_directory(package)
            trusted_directory(package / "rootfs")
            trusted_file(package / "MANIFEST.sha256")

            entries = parse_manifest(
                (package / "MANIFEST.sha256").read_text(
                    encoding="utf-8"
                )
            )

            for relative in entries:

                trusted_file(
                    package / "rootfs" / relative
                )

            guard = load_update_guard()

            with guard.deployment_lock():

                guard.require_clean_transaction()
                guard.publish_update_status(False, False)

                previous = guard.WORKSPACE / "previous"

                if previous.exists() or previous.is_symlink():
                    raise RuntimeError(
                        "Existing rollback history requires review"
                    )

                install(package, adopt=adopt)

                guard.refresh_update_status(
                    PRODUCTION_UPDATES_ENABLED
                )

        else:

            raise RuntimeError("Invalid arguments")

    except Exception as error:

        print("[ERROR]", error)
        sys.exit(1)
