import re
from pathlib import Path

from core.adapter_control import (
    validate, mode, run, NM
)

from core.adapter_names import friendly_name


def recovery_name(entry):

    device = (entry / "device").resolve(strict=True)

    for parent in (device, *device.parents):

        vendor = parent / "idVendor"
        product = parent / "idProduct"

        if vendor.exists() and product.exists():

            usb_id = (
                vendor.read_text().strip() + ":" +
                product.read_text().strip()
            )

            return friendly_name({
                "interface": entry.name,
                "usb": True,
                "usb_id": usb_id
            })

    return entry.name


NET = Path("/sys/class/net")


def discover():

    adapters = []

    for entry in sorted(NET.iterdir()):

        iface = entry.name

        if iface.startswith("kismon"):
            continue

        if not (entry / "phy80211").exists():
            continue

        try:
            validate(iface)

            current_mode = mode(iface)

            if current_mode != "managed":
                continue

            phy = (entry / "phy80211").resolve(
                strict=True
            )

            device = (entry / "device").resolve(
                strict=True
            )

            nm_state = run(
                NM, "-g", "GENERAL.STATE",
                "device", "show", iface
            )

            match = re.match(r"\d+", nm_state)

            if not match:
                continue

            state_code = int(match.group())

            virtual = []

            for candidate in NET.iterdir():

                if not re.fullmatch(
                    r"kismon[0-9]+", candidate.name
                ):
                    continue

                try:
                    same_phy = (
                        candidate / "phy80211"
                    ).resolve(strict=True) == phy

                    same_device = (
                        candidate / "device"
                    ).resolve(strict=True) == device

                    if same_phy and same_device:
                        if mode(candidate.name) == "monitor":
                            virtual.append(candidate.name)

                except Exception:
                    continue

            required = (
                state_code == 10 or bool(virtual)
            )

            eligible = (
                required and state_code in (10, 30)
            )

            adapters.append({
                "interface": iface,
                "name": recovery_name(entry),
                "mode": current_mode,
                "nm_state": nm_state,
                "virtual": sorted(virtual),
                "recovery_required": required,
                "eligible": eligible
            })

        except Exception:
            continue

    return adapters
