"""MIXU CYBERLINK - Installation package verification."""

import hashlib
import re
import stat
import sys
from pathlib import Path, PurePosixPath

if len(sys.argv) != 2:
    raise SystemExit("Usage: verify-package.py PACKAGE")

package = Path(sys.argv[1]).resolve(strict=True)
root = package / "rootfs"
manifest = package / "MANIFEST.sha256"

if not root.is_dir() or root.is_symlink():
    raise RuntimeError("Invalid package root")

if not manifest.is_file() or manifest.is_symlink():
    raise RuntimeError("Invalid manifest")

prefixes = (
    "opt/mixu-cyberlink/",
    "usr/local/lib/mixu-cyberlink/root_engine/"
)

executables = {
    "usr/local/bin/mixu-cyberlink",
    "usr/local/bin/mixu-cyberlink-control",
    "usr/local/bin/mixu-wifi-v3-control",
    "opt/mixu-cyberlink/desktop/launch-cyberlink.sh"
}

allowed_files = executables | {
    "usr/share/applications/org.mixu.cyberlink.desktop"
}

expected = {}

for line in manifest.read_text(
    encoding="utf-8"
).splitlines():

    digest, relative = line.split("  ", 1)
    path = PurePosixPath(relative)

    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise RuntimeError("Invalid checksum")

    if (
        path.is_absolute()
        or ".." in path.parts
        or str(path) != relative
    ):
        raise RuntimeError("Invalid installation path")

    if not (
        relative.startswith(prefixes)
        or relative in allowed_files
    ):
        raise RuntimeError("Unexpected installation path")

    if relative in expected:
        raise RuntimeError("Duplicate manifest entry")

    expected[relative] = digest

actual = set()

for path in root.rglob("*"):

    info = path.lstat()

    if stat.S_ISDIR(info.st_mode):
        continue

    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError(f"Invalid file: {path}")

    relative = path.relative_to(root).as_posix()
    actual.add(relative)

    if relative not in expected:
        raise RuntimeError(f"Unexpected file: {relative}")

    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    if digest != expected[relative]:
        raise RuntimeError(f"Checksum mismatch: {relative}")

    required_mode = (
        0o755 if relative in executables else 0o644
    )

    if stat.S_IMODE(info.st_mode) != required_mode:
        raise RuntimeError(f"Invalid permissions: {relative}")

if actual != set(expected):
    raise RuntimeError("Incomplete package")

if not allowed_files.issubset(actual):
    raise RuntimeError("Required components missing")

print("[PASS] Installation path validation")
print("[PASS] No symbolic links or special files")
print("[PASS] No unexpected files")
print("[PASS] Manifest completeness")
print("[PASS] SHA256 verification")
print("[PASS] File permissions")
print("[PASS] Required launchers and desktop entry")

print("Verified files:", len(actual))
print("[PASS] INSTALLATION PACKAGE VERIFIED")
