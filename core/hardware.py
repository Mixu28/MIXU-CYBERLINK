#!/usr/bin/env python3

from pathlib import Path
import subprocess
import json

NET = Path("/sys/class/net")


def run(*args):
    try:
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=5
        )
        return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def read_value(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def get_driver(device):
    driver = device / "driver"

    if driver.exists():
        return driver.resolve().name

    return "unknown"


def get_usb_info(device):
    for parent in (device, *device.parents):

        vendor = read_value(parent / "idVendor")
        product = read_value(parent / "idProduct")

        if vendor and product:
            return {
                "usb": True,
                "usb_id": f"{vendor}:{product}",
                "manufacturer": read_value(
                    parent / "manufacturer"
                ),
                "product": read_value(
                    parent / "product"
                ),
                "usb_speed": read_value(
                    parent / "speed"
                )
            }

    return {"usb": False}


def get_wireless_info(iface):
    output = run("/sbin/iw", "dev", iface, "info")
    info = {}

    for line in output.splitlines():
        parts = line.strip().split(maxsplit=1)

        if len(parts) == 2:
            key, value = parts

            if key in (
                "type", "channel",
                "txpower", "wiphy"
            ):
                info[key] = value

    return info


def get_ipv4(iface):
    output = run(
        "/sbin/ip", "-j", "-4",
        "addr", "show", "dev", iface
    )

    try:
        data = json.loads(output)

        return [
            entry["local"]
            for device in data
            for entry in device.get("addr_info", [])
            if "local" in entry
        ]

    except (ValueError, KeyError):
        return []


def discover_adapters():
    adapters = []

    for interface in sorted(NET.iterdir()):

        iface = interface.name
        wireless = get_wireless_info(iface)

        if "type" not in wireless:
            continue

        device = (interface / "device").resolve()
        usb = get_usb_info(device)

        adapter = {
            "interface": iface,
            "mac": read_value(interface / "address"),
            "driver": get_driver(device),
            "category": (
                "EXTERNAL USB"
                if usb["usb"]
                else "INTERNAL / NON-USB"
            ),
            "protected": not usb["usb"],
            "ipv4": get_ipv4(iface),
            **usb,
            **wireless
        }

        adapters.append(adapter)

    return adapters


if __name__ == "__main__":
    print(json.dumps(
        discover_adapters(),
        indent=4,
        ensure_ascii=False
    ))
