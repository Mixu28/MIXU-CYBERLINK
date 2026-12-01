"""MIXU CYBERLINK - Deployment module bundle builder."""

import hashlib
import shutil
import tempfile

from pathlib import Path

BASE = Path(__file__).resolve().parents[1]

MODULES = {
    "system-deployment.py":
        "installer/system-deployment.py",

    "root_update_guard.py":
        "installer/root_update_guard.py",

    "root_transaction.py":
        "installer/root_transaction.py",

    "file_transaction.py":
        "installer/file_transaction.py",

    "update_security.py":
        "core/update_security.py",

    "update_transfer.py":
        "core/update_transfer.py"
}

for name, relative in MODULES.items():

    source = BASE / relative

    if source.is_symlink() or not source.is_file():
        raise RuntimeError(
            f"Invalid source: {source}"
        )

    compile(
        source.read_text(encoding="utf-8"),
        str(source),
        "exec"
    )

    print("[PASS] Source:", name)

bundle = Path(tempfile.mkdtemp(
    prefix="deployment-bundle-",
    dir=BASE / "installer"
))

bundle.chmod(0o700)

manifest = []

for name, relative in sorted(MODULES.items()):

    target = bundle / name

    shutil.copyfile(
        BASE / relative,
        target
    )

    target.chmod(0o600)

    digest = hashlib.sha256(
        target.read_bytes()
    ).hexdigest()

    manifest.append(f"{digest}  {name}\n")

    print("[PASS] Bundled:", name)

path = bundle / "SHA256SUMS.txt"

path.write_text(
    "".join(manifest),
    encoding="utf-8"
)

path.chmod(0o600)

print()
print("Modules:", len(MODULES))
print("Bundle:", bundle)
print("[PASS] DEPLOYMENT BUNDLE BUILD")
