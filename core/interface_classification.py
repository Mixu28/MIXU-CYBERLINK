"""MIXU CYBERLINK - Interface Classification."""

import re
from pathlib import Path

NET = Path("/sys/class/net")


def classify(iface, hardware_type, naming_type):

    if not isinstance(iface, str) or not iface:
        return "unknown"

    if re.fullmatch(r"kismon[0-9]+", iface):
        return "auxiliary"

    if hardware_type == 1 and naming_type == 4:
        return "managed_candidate"

    return "unverified"


def inspect_interface(iface):

    if not isinstance(iface, str):
        return "unknown"

    if not re.fullmatch(
        r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,14}", iface
    ):
        return "unknown"

    entry = NET / iface

    try:

        if not (entry / "phy80211").exists():
            return "unknown"

        hardware_type = int(
            (entry / "type").read_text().strip()
        )

        naming_type = int(
            (entry / "name_assign_type").read_text().strip()
        )

        return classify(
            iface,
            hardware_type,
            naming_type
        )

    except (OSError, ValueError):

        return "unknown"
