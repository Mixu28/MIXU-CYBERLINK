"""MIXU CYBERLINK - Linux installation package builder."""

import hashlib
import shutil
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]

BUILD = Path(tempfile.mkdtemp(
    prefix="package-",
    dir=BASE / "installer"
))

ROOT = BUILD / "rootfs"

APP = ROOT / "opt/mixu-cyberlink"
ENGINE = ROOT / "usr/local/lib/mixu-cyberlink/root_engine"
BIN = ROOT / "usr/local/bin"
DESKTOP = ROOT / "usr/share/applications"

for directory in (APP, ENGINE, BIN, DESKTOP):
    directory.mkdir(parents=True, exist_ok=True)


def copy_file(source, destination, mode=0o644):

    if source.is_symlink() or not source.is_file():
        raise RuntimeError(f"Invalid source: {source}")

    destination.parent.mkdir(parents=True, exist_ok=True)

    shutil.copyfile(source, destination)
    destination.chmod(mode)


def copy_directory(source, destination):

    for item in sorted(source.rglob("*")):

        relative = item.relative_to(source)

        if any(
            part in ("__pycache__", ".git")
            for part in relative.parts
        ):
            continue

        if item.is_symlink():
            raise RuntimeError(f"Unexpected symlink: {item}")

        if any(
            part in ("backups", "logs", "__pycache__", ".git")
            for part in relative.parts
        ):
            continue

        name = item.name.lower()

        if (
            ".before_" in name
            or name.endswith((
                ".pyc", ".pyo", ".bak", ".old", "~",
                ".key", ".pem", ".p12", ".pfx",
                ".pcap", ".pcapng", ".kismet", ".log"
            ))
            or name == ".env"
            or name.startswith(".env.")
        ):
            continue

        if item.is_file():
            copy_file(item, destination / relative)


# Application

for name in ("main.py", "VERSION", "CHANGELOG.md"):
    copy_file(BASE / name, APP / name)

for name in ("core", "gui", "modules", "locales", "assets"):
    copy_directory(BASE / name, APP / name)

copy_file(
    BASE / "desktop/launch-cyberlink.sh",
    APP / "desktop/launch-cyberlink.sh",
    0o755
)

print("[PASS] Application payload")


# Root Security Engine

for source in sorted(
    (BASE / "staging/root_integration").glob("*.py")
):
    copy_file(source, ENGINE / source.name)

for name in (
    "mixu-cyberlink-control",
    "mixu-wifi-v3-control"
):
    copy_file(
        BASE / "staging/deployment/mixu-wifi-v3-control",
        BIN / name,
        0o755
    )

print("[PASS] Root helper payload")


# System launcher

launcher = BIN / "mixu-cyberlink"

launcher.write_text(
    "#!/bin/bash\n"
    "set -eu\n"
    "exec 9</var/lib/mixu-cyberlink/deployment.lock\n"
    "/usr/bin/flock -s -n 9 || exit 1\n"
    "test ! -e /var/lib/mixu-cyberlink/maintenance-required || exit 1\n"
    "test ! -L /var/lib/mixu-cyberlink/maintenance-required || exit 1\n"
    'exec /opt/mixu-cyberlink/desktop/launch-cyberlink.sh "$@"\n',
    encoding="utf-8"
)

launcher.chmod(0o755)

print("[PASS] System launcher")


# Desktop integration

icon = APP / "assets/icons/master_original.png"

assert icon.is_file(), "Application icon missing"

entry = DESKTOP / "org.mixu.cyberlink.desktop"

entry.write_text(
    """[Desktop Entry]
Type=Application
Name=MIXU CYBERLINK PROFESSIONAL
Comment=Wireless and Network Control Center
Exec=/usr/local/bin/mixu-cyberlink
Icon=/opt/mixu-cyberlink/assets/icons/master_original.png
Terminal=false
Categories=Network;Utility;
StartupNotify=true
""",
    encoding="utf-8"
)

entry.chmod(0o644)

print("[PASS] Desktop entry")


# Offline Python syntax validation

for source in sorted(ROOT.rglob("*.py")):
    compile(
        source.read_text(encoding="utf-8"),
        str(source),
        "exec"
    )

print("[PASS] Python source validation")


# Installation manifest

manifest = BUILD / "MANIFEST.sha256"

files = sorted(
    path for path in ROOT.rglob("*")
    if path.is_file()
)

with manifest.open("w", encoding="utf-8") as output:

    for path in files:

        digest = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        relative = path.relative_to(ROOT)

        output.write(f"{digest}  {relative}\n")


# Verify generated package

for line in manifest.read_text(
    encoding="utf-8"
).splitlines():

    expected, relative = line.split("  ", 1)

    actual = hashlib.sha256(
        (ROOT / relative).read_bytes()
    ).hexdigest()

    assert actual == expected, relative

print("[PASS] SHA256 installation manifest")
print("[PASS] Package integrity verified")

print()
print("Version:", (APP / "VERSION").read_text().strip())
print("Files:", len(files))
print("Package:", BUILD)
print()
print("[PASS] INSTALL02 PACKAGE BUILD")
