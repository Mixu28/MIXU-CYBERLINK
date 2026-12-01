"""MIXU CYBERLINK - USB Approval Security."""

import re
import os
import tempfile
from pathlib import Path


def normalize_usb_id(value):

    if not isinstance(value, str):
        raise ValueError("Invalid USB ID")

    value = value.strip().lower()

    if not re.fullmatch(
        r"[0-9a-f]{4}:[0-9a-f]{4}",
        value
    ):
        raise ValueError("Invalid USB ID")

    return value


def parse_approvals(text):

    result = set()

    for line in text.splitlines():

        line = line.split("#", 1)[0].strip()

        if line:
            result.add(
                normalize_usb_id(line)
            )

    return result


def update_approvals(current, usb_id, action):

    usb_id = normalize_usb_id(usb_id)

    updated = {
        normalize_usb_id(value)
        for value in current
    }

    if action == "approve":

        updated.add(usb_id)

    elif action == "revoke":

        updated.discard(usb_id)

    else:

        raise ValueError("Invalid approval action")

    return updated


def serialize_approvals(values):

    normalized = {
        normalize_usb_id(value)
        for value in values
    }

    return "".join(
        value + "\n"
        for value in sorted(normalized)
    )


def write_test_config(path, values):

    path = Path(path)

    if path.is_symlink():
        raise RuntimeError("Symbolic link rejected")

    content = serialize_approvals(values)

    temporary = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".approval-",
            delete=False
        ) as handle:

            temporary = Path(handle.name)

            os.fchmod(handle.fileno(), 0o644)

            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(temporary, path)

    finally:

        if temporary is not None:
            temporary.unlink(missing_ok=True)
