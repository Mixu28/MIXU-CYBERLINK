"""MIXU CYBERLINK - System Tool Discovery."""

import shutil

SYSTEM_PATH = (
    "/usr/bin:/usr/sbin:"
    "/bin:/sbin:"
    "/usr/local/bin:/usr/local/sbin"
)


def find_tool(name):

    if not isinstance(name, str):
        return None

    if not name or "/" in name:
        return None

    return shutil.which(
        name, path=SYSTEM_PATH
    )
