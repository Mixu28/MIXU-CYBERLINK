"""MIXU CYBERLINK - Kismet Session Inventory."""

from pathlib import Path

NET = Path("/sys/class/net")


def snapshot():

    interfaces = {}

    for entry in sorted(NET.iterdir()):

        if not (entry / "phy80211").exists():
            continue

        index = int(
            (entry / "ifindex").read_text().strip()
        )

        if index <= 0:
            raise RuntimeError("Invalid interface index")

        interfaces[entry.name] = {
            "interface": entry.name,
            "ifindex": index,
            "phy": str(
                (entry / "phy80211").resolve(strict=True)
            ),
            "device": str(
                (entry / "device").resolve(strict=True)
            )
        }

    return interfaces


def compare(before, after):

    added = sorted(
        set(after) - set(before)
    )

    removed = sorted(
        set(before) - set(after)
    )

    changed = sorted(
        name for name in set(before) & set(after)
        if before[name] != after[name]
    )

    unchanged = sorted(
        name for name in set(before) & set(after)
        if before[name] == after[name]
    )

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged": unchanged
    }


def classified_inventory():

    from core.interface_classification import (
        inspect_interface
    )

    inventory = snapshot()

    report = {}

    for name, item in inventory.items():

        related = sorted(
            other_name
            for other_name, other in inventory.items()
            if other_name != name
            and other["phy"] == item["phy"]
            and other["device"] == item["device"]
        )

        report[name] = {
            **item,
            "classification": inspect_interface(name),
            "related_interfaces": related
        }

    if snapshot() != inventory:
        raise RuntimeError(
            "Interface inventory changed during inspection"
        )

    return report


def session_report(before, after):

    result = compare(before, after)

    report = {}

    for name in sorted(after):

        if name in result["added"]:
            state = "new_unverified"

        elif name in result["changed"]:
            state = "changed_unverified"

        else:
            state = "preexisting"

        report[name] = {
            **after[name],
            "session_state": state,
            "ownership_verified": False
        }

    return {
        "interfaces": report,
        "removed": result["removed"]
    }
