"""MIXU CYBERLINK - Dynamic IPv4 Gateway."""

import ipaddress
import json
import subprocess

from core.system_tools import find_tool


def parse_gateway(routes):

    if not isinstance(routes, list):
        return None

    for route in routes:

        if not isinstance(route, dict):
            continue

        gateway = route.get("gateway")

        if not isinstance(gateway, str):
            continue

        try:
            address = ipaddress.IPv4Address(gateway)

        except ValueError:
            continue

        if (
            address.is_unspecified
            or address.is_multicast
            or address.is_loopback
        ):
            continue

        return {
            "gateway": str(address),
            "interface": route.get("dev", "")
        }

    return None


def get_gateway():

    executable = find_tool("ip")

    if not executable:
        return None

    try:

        result = subprocess.run(
            [
                executable,
                "-j", "-4", "route",
                "get", "1.1.1.1"
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=True
        )

        return parse_gateway(
            json.loads(result.stdout)
        )

    except (
        OSError,
        ValueError,
        subprocess.SubprocessError
    ):
        return None
