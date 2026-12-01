"""MIXU CYBERLINK - Update Manager V1.0."""

import re
from core.paths import (
    VERSION_FILE,
    CHANGELOG_FILE
)

# Configured before the public GitHub release.
REPOSITORY = "Mixu28/MIXU-CYBERLINK"

def parse_version(value):

    match = re.fullmatch(
        r"v?(\d+)\.(\d+)\.(\d+)",
        value.strip()
    )

    if not match:
        raise ValueError("Invalid stable version")

    return tuple(int(part) for part in match.groups())


def installed_version():

    value = VERSION_FILE.read_text(
        encoding="utf-8"
    ).strip()

    parse_version(value)

    return value


def compare_versions(current, available):

    a = parse_version(current)
    b = parse_version(available)

    return (b > a) - (b < a)


def local_changelog():

    return CHANGELOG_FILE.read_text(
        encoding="utf-8"
    )


def update_status():

    return {
        "installed_version": installed_version(),
        "available_version": None,
        "repository_configured": bool(REPOSITORY),
        "signature_verification_ready": False,
        "installation_available": False,
        "rollback_available": False
    }
