"""MIXU CYBERLINK - Adapter Protection Engine."""

import json
import subprocess
import ipaddress
from pathlib import Path

from core.system_tools import find_tool


def read_json(*args):

    executable = find_tool("ip")

    if not executable:
        raise RuntimeError("ip unavailable")

    result = subprocess.run(
        [executable, *args],
        capture_output=True,
        text=True,
        timeout=3,
        check=True
    )

    data = json.loads(result.stdout)

    if not isinstance(data, list):
        raise RuntimeError("Invalid network data")

    return data


def active_interfaces(addresses, routes):

    protected = set()

    for entry in addresses:

        iface = entry.get("ifname")

        if not iface or iface == "lo":
            continue

        for address in entry.get("addr_info", []):

            local = address.get("local")

            if not local:
                continue

            value = ipaddress.ip_address(local)

            if not value.is_loopback and not value.is_unspecified:
                protected.add(iface)

    for route in routes:

        iface = route.get("dev")

        if iface and iface != "lo":
            protected.add(iface)

        for hop in route.get("nexthops", []):

            iface = hop.get("dev")

            if iface and iface != "lo":
                protected.add(iface)

    return protected


def get_network_protection():

    try:

        addresses = read_json(
            "-j", "addr", "show"
        )

        routes = read_json(
            "-j", "-4", "route",
            "show", "table", "all"
        )

        routes += read_json(
            "-j", "-6", "route",
            "show", "table", "all"
        )

        return active_interfaces(
            addresses, routes
        )

    except Exception:
        return None


def protection_reason(device, protected):

    if not device.get("usb"):
        return "internal"

    if protected is None:
        return "unknown_state"

    if device.get("interface") in protected:
        return "active_network"

    return "available"


def networkmanager_active(states):

    protected = set()

    for iface, state in states.items():

        if not iface or iface == "lo":
            continue

        # Only known inactive states are accepted.
        if state not in (10, 20, 30):
            protected.add(iface)

    return protected


def get_nm_protection():

    executable = find_tool("nmcli")

    if not executable:
        raise RuntimeError("NetworkManager unavailable")

    result = subprocess.run(
        [
            executable,
            "-t", "--escape", "no",
            "-f", "DEVICE,STATE",
            "device", "status"
        ],
        capture_output=True,
        text=True,
        timeout=3,
        check=True,
        env={
            "PATH": "/usr/bin:/usr/sbin:/bin:/sbin",
            "LC_ALL": "C"
        }
    )

    states = {}

    for line in result.stdout.splitlines():

        iface, separator, state = line.partition(":")

        if not separator or not iface or not state:
            raise RuntimeError("Invalid NetworkManager data")

        inactive = {
            "unmanaged": 10,
            "unavailable": 20,
            "disconnected": 30
        }

        states[iface] = inactive.get(state, 100)

    if not states:
        raise RuntimeError("Empty NetworkManager data")

    return networkmanager_active(states)


def expand_phy_protection(protected, phy_map):

    active_phys = {
        phy_map[iface]
        for iface in protected
        if iface in phy_map
    }

    return set(protected) | {
        iface
        for iface, phy in phy_map.items()
        if phy in active_phys
    }


def get_phy_map():

    result = {}

    for entry in Path("/sys/class/net").iterdir():

        phy = entry / "phy80211"

        if phy.exists():

            result[entry.name] = str(
                phy.resolve(strict=True)
            )

    return result


def get_smart_protection():

    try:

        protected = get_network_protection()

        if protected is None:
            return None

        protected |= get_nm_protection()

        return expand_phy_protection(
            protected,
            get_phy_map()
        )

    except Exception:
        return None
