"""MIXU CYBERLINK - Trusted Hardware Validation."""

import re
from pathlib import Path

NET = Path("/sys/class/net")
DEVICES = Path("/sys/devices")


def validate_interface_name(iface):

    if isinstance(iface, str) and iface.startswith('-'):
        raise RuntimeError("Unsafe interface name")

    if not isinstance(iface, str):
        raise ValueError("Invalid interface")

    if iface in (".", ".."):
        raise ValueError("Invalid interface")

    if not re.fullmatch(
        r"[a-zA-Z0-9_.-]{1,15}", iface
    ):
        raise ValueError("Invalid interface")

    return iface


def _identify_usb_wlan(iface):

    iface = validate_interface_name(iface)

    entry = NET / iface

    if not entry.exists():
        raise RuntimeError("Interface not found")

    if not (entry / "phy80211").exists():
        raise RuntimeError("Not a wireless interface")

    device = (entry / "device").resolve(
        strict=True
    )

    if not device.is_relative_to(DEVICES):
        raise RuntimeError("Invalid hardware path")

    for parent in (device, *device.parents):

        if not parent.is_relative_to(DEVICES):
            break

        vendor = parent / "idVendor"
        product = parent / "idProduct"

        if not vendor.is_file():
            continue

        if not product.is_file():
            continue

        usb_id = (
            vendor.read_text().strip().lower()
            + ":"
            + product.read_text().strip().lower()
        )

        if not re.fullmatch(
            r"[0-9a-f]{4}:[0-9a-f]{4}",
            usb_id
        ):
            raise RuntimeError("Invalid USB identity")

        subsystem = (parent / "subsystem").resolve(
            strict=True
        )

        if subsystem != Path("/sys/bus/usb"):
            raise RuntimeError("Invalid USB subsystem")

        return {
            "interface": iface,
            "usb_id": usb_id,
            "device": str(device)
        }

    raise RuntimeError("Non-USB hardware protected")

def read_interface_index(iface):

    validate_interface_name(iface)

    value = int(
        (NET / iface / "ifindex").read_text().strip()
    )

    if value <= 0:
        raise RuntimeError("Invalid interface index")

    return value


def identify_usb_wlan(iface):

    before = read_interface_index(iface)

    identity = _identify_usb_wlan(iface)

    after = read_interface_index(iface)

    if before != after:
        raise RuntimeError(
            "Interface identity changed"
        )

    identity["ifindex"] = after

    return identity



def wireless_inventory():

    result = {}

    for entry in sorted(NET.iterdir()):

        if not (entry / "phy80211").exists():
            continue

        iface = validate_interface_name(entry.name)

        result[iface] = {
            "ifindex": read_interface_index(iface),
            "phy": str(
                (entry / "phy80211").resolve(strict=True)
            ),
            "device": str(
                (entry / "device").resolve(strict=True)
            )
        }

    return result


def usb_wlan_inventory():

    before = wireless_inventory()

    inventory = {}

    for iface in before:

        try:
            identity = identify_usb_wlan(iface)

        except RuntimeError as exc:

            if str(exc) != "Non-USB hardware protected":
                raise

            continue

        if identity["ifindex"] != before[iface]["ifindex"]:
            raise RuntimeError("Interface index changed")

        if identity["device"] != before[iface]["device"]:
            raise RuntimeError("Hardware path changed")

        inventory[iface] = identity

    if wireless_inventory() != before:
        raise RuntimeError("Wireless inventory changed")

    return inventory
