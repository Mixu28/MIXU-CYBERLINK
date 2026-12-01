"""MIXU CYBERLINK - Update Signature Verification."""

import hashlib
import hmac
import json
import re
import subprocess
from pathlib import Path

OPENSSL = "/usr/bin/openssl"

TRUSTED_KEY = Path(
    "/etc/mixu-cyberlink/release-public.pem"
)

MAX_MANIFEST = 16384


class SecurityError(RuntimeError):
    pass


def parse_version(value):

    if not isinstance(value, str):
        raise SecurityError("invalid_version")

    if not re.fullmatch(
        r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}",
        value
    ):
        raise SecurityError("invalid_version")

    return tuple(map(int, value.split(".")))


def sha256_file(path):

    digest = hashlib.sha256()

    with Path(path).open("rb") as source:

        while True:

            chunk = source.read(1024 * 1024)

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


def verify_signature(manifest, signature, public_key):

    manifest = Path(manifest)
    signature = Path(signature)
    public_key = Path(public_key)

    if not public_key.is_file():
        raise SecurityError("trusted_key_missing")

    if not manifest.is_file():
        raise SecurityError("manifest_missing")

    if not signature.is_file():
        raise SecurityError("signature_missing")

    if not 0 < manifest.stat().st_size <= MAX_MANIFEST:
        raise SecurityError("invalid_manifest_size")

    if signature.stat().st_size != 64:
        raise SecurityError("invalid_signature_size")

    try:

        result = subprocess.run(
            [
                OPENSSL,
                "pkeyutl",
                "-verify",
                "-pubin",
                "-inkey", str(public_key),
                "-rawin",
                "-in", str(manifest),
                "-sigfile", str(signature)
            ],
            capture_output=True,
            timeout=10,
            check=False,
            env={
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C"
            }
        )

    except (OSError, subprocess.TimeoutExpired):
        raise SecurityError("verification_failed")

    if result.returncode != 0:
        raise SecurityError("invalid_signature")

    return True


def verify_update(
    package,
    manifest,
    signature,
    current_version,
    public_key=TRUSTED_KEY
):

    package = Path(package)
    manifest = Path(manifest)

    verify_signature(
        manifest,
        signature,
        public_key
    )

    try:

        data = json.loads(
            manifest.read_text(encoding="utf-8")
        )

    except (ValueError, OSError):
        raise SecurityError("invalid_manifest")

    if not isinstance(data, dict):
        raise SecurityError("invalid_manifest")

    if data.get("product") != "MIXU-CYBERLINK":
        raise SecurityError("wrong_product")

    if type(data.get("schema")) is not int:
        raise SecurityError("invalid_schema")

    if data["schema"] != 1:
        raise SecurityError("invalid_schema")

    available = parse_version(data.get("version"))
    current = parse_version(current_version)

    if available <= current:
        raise SecurityError("version_not_newer")

    if data.get("filename") != package.name:
        raise SecurityError("filename_mismatch")

    expected = data.get("sha256")

    if not isinstance(expected, str):
        raise SecurityError("invalid_hash")

    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise SecurityError("invalid_hash")

    if not package.is_file():
        raise SecurityError("package_missing")

    expected_size = data.get("size")

    if type(expected_size) is not int:
        raise SecurityError("invalid_package_size")

    if expected_size <= 0:
        raise SecurityError("invalid_package_size")

    if package.stat().st_size != expected_size:
        raise SecurityError("package_size_mismatch")

    actual = sha256_file(package)

    if not hmac.compare_digest(actual, expected):
        raise SecurityError("package_hash_mismatch")

    return {
        "product": "MIXU-CYBERLINK",
        "version": data["version"],
        "signature_verified": True,
        "package_verified": True,
        "sha256": actual
    }
