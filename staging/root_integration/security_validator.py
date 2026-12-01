"""MIXU CYBERLINK - Live Security Validator."""

from pathlib import Path

from .hardware_guard import identify_usb_wlan
from .network_guard import get_smart_protection
from .approval_guard import parse_approvals
from .config_guard import read_trusted_config
from .security_policy import evaluate_policy

CONFIG = Path("/etc/mixu-wifi-v3/approved-usb")


def validate_live(iface):

    try:

        identity = identify_usb_wlan(iface)

        from .interface_classification import inspect_interface

        if inspect_interface(iface) == "auxiliary":
            return False, "auxiliary_interface_protected"

        net = Path("/sys/class/net")
        selected = net / iface

        phy = (selected / "phy80211").resolve(strict=True)
        device = (selected / "device").resolve(strict=True)

        for entry in net.iterdir():

            if entry.name == iface:
                continue

            other_phy = entry / "phy80211"

            if not other_phy.exists():
                continue

            if other_phy.resolve(strict=True) == phy:
                return False, "shared_phy_protected"

            other_device = entry / "device"

            if (
                other_device.exists()
                and other_device.resolve(strict=True) == device
            ):
                return False, "shared_device_protected"

    except Exception:

        return False, "hardware_unverified"

    try:

        approved = parse_approvals(
            read_trusted_config(CONFIG)
        )

    except Exception:

        return False, "approval_state_unknown"

    try:

        protected = get_smart_protection()

    except Exception:

        return False, "network_state_unknown"

    allowed, reason = evaluate_policy(
        identity, approved, protected
    )

    if not allowed:

        return False, reason

    try:

        current = identify_usb_wlan(iface)

        if current != identity:

            return False, "hardware_changed"

    except Exception:

        return False, "hardware_changed"

    return True, "available"


def validate_approval_live(iface, action):

    from .hardware_guard import usb_wlan_inventory

    from .interface_classification import (
        inspect_interface
    )

    from .security_policy import (
        evaluate_approval_policy,
        evaluate_model_scope
    )

    try:

        inventory = usb_wlan_inventory()

        identity = inventory.get(iface)

        if identity is None:
            return False, "hardware_unverified"

        classification = inspect_interface(iface)

    except Exception:

        return False, "hardware_state_unknown"

    try:

        approved = parse_approvals(
            read_trusted_config(CONFIG)
        )

    except Exception:

        return False, "approval_state_unknown"

    try:

        protected = get_smart_protection()

    except Exception:

        return False, "network_state_unknown"

    allowed, reason = evaluate_approval_policy(
        identity,
        approved,
        protected,
        classification,
        action
    )

    if allowed is not True:
        return False, reason

    allowed, reason = evaluate_model_scope(
        identity["usb_id"],
        inventory,
        protected
    )

    if allowed is not True:
        return False, reason

    try:

        if usb_wlan_inventory() != inventory:
            return False, "hardware_changed"

        if inspect_interface(iface) != classification:
            return False, "interface_changed"

        if get_smart_protection() != protected:
            return False, "network_state_changed"

        if parse_approvals(
            read_trusted_config(CONFIG)
        ) != approved:
            return False, "approval_state_changed"

    except Exception:

        return False, "validation_failed"

    return True, "approval_candidate"


def capture_approval_identity(iface, action):

    before = identify_usb_wlan(iface)

    allowed, reason = validate_approval_live(
        iface, action
    )

    if allowed is not True:
        raise RuntimeError(
            "Approval protection: " + reason
        )

    after = identify_usb_wlan(iface)

    if before != after:
        raise RuntimeError(
            "Approval hardware identity changed"
        )

    return dict(after)


def verify_approval_identity(iface, action, expected):

    if not isinstance(expected, dict):
        raise RuntimeError(
            "Missing approval identity"
        )

    if expected.get("interface") != iface:
        raise RuntimeError(
            "Approval interface mismatch"
        )

    current = capture_approval_identity(
        iface, action
    )

    if current != expected:
        raise RuntimeError(
            "Approval hardware identity changed"
        )

    return True
