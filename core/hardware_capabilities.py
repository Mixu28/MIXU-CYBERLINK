"""MIXU CYBERLINK - Hardware Capability Engine."""

import re
import subprocess

from core.system_tools import find_tool


def parse_capabilities(output):

    modes = []

    match = re.search(
        r"Supported interface modes:\n"
        r"((?:[ \t]+\*[^\n]*\n)+)",
        output
    )

    if match:

        modes = [
            line.strip().lstrip("*").strip()
            for line in match.group(1).splitlines()
        ]

    bands = set()

    for value in re.findall(
        r"\*\s+(\d+(?:\.\d+)?)\s+MHz",
        output
    ):

        freq = float(value)

        if 2400 <= freq < 2500:
            bands.add("2.4 GHz")

        elif 4900 <= freq < 5925:
            bands.add("5 GHz")

        elif 5925 <= freq <= 7125:
            bands.add("6 GHz")

    return {
        "modes": modes,
        "bands": sorted(bands),
        "managed": "managed" in modes,
        "monitor": "monitor" in modes,
        "reported_compatible": (
            "managed" in modes
            and "monitor" in modes
            and bool(bands)
        )
    }


def inspect_hardware(device):

    if not device.get("usb"):
        return None

    phy = str(device.get("wiphy", ""))

    if not re.fullmatch(r"[0-9]+", phy):
        return None

    executable = find_tool("iw")

    if not executable:
        return None

    try:

        result = subprocess.run(
            [executable, "phy", "phy" + phy, "info"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True
        )

        capabilities = parse_capabilities(
            result.stdout
        )

        return {
            "interface": device["interface"],
            "usb_id": device.get("usb_id"),
            "driver": device.get("driver"),
            **capabilities
        }

    except (
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError
    ):
        return None
