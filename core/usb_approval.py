"""MIXU CYBERLINK - USB Approval Engine."""

import re
from pathlib import Path

from core.paths import USB_APPROVAL_FILE as CONFIG


def normalize_usb_id(value):

    if not isinstance(value, str):
        return None

    value = value.strip().lower()

    if not re.fullmatch(
        r"[0-9a-f]{4}:[0-9a-f]{4}",
        value
    ):
        return None

    return value


def parse_approved_usb(text):

    approved = set()

    for line in text.splitlines():

        line = line.split("#", 1)[0].strip()

        if not line:
            continue

        value = normalize_usb_id(line)

        if value is None:
            raise ValueError("Invalid USB approval entry")

        approved.add(value)

    return approved


def get_approved_usb():

    try:

        return parse_approved_usb(
            CONFIG.read_text(encoding="utf-8")
        )

    except (OSError, ValueError):
        return None


def approval_status(device, approved):

    if not device.get("usb"):
        return "internal"

    usb_id = normalize_usb_id(
        device.get("usb_id")
    )

    if usb_id is None:
        return "invalid_hardware"

    if approved is None:
        return "unknown_state"

    if usb_id in approved:
        return "approved"

    return "approval_required"
