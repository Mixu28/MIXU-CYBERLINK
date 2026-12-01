"""MIXU CYBERLINK - Operation Identity Guard."""

from .hardware_guard import identify_usb_wlan
from .security_validator import validate_live


def capture_identity(iface):

    before = identify_usb_wlan(iface)

    allowed, reason = validate_live(iface)

    if allowed is not True:
        raise RuntimeError(
            "Security protection: " + reason
        )

    after = identify_usb_wlan(iface)

    if before != after:
        raise RuntimeError("Hardware identity changed")

    return dict(after)


def verify_identity(iface, expected):

    if not isinstance(expected, dict):
        raise RuntimeError("Missing hardware identity")

    if expected.get("interface") != iface:
        raise RuntimeError("Interface mismatch")

    current = capture_identity(iface)

    if current != expected:
        raise RuntimeError("Hardware identity changed")

    return True
