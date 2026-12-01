
"""MIXU CYBERLINK - Approval Entry Candidate."""

import os
from pathlib import Path

from .hardware_guard import validate_interface_name
from .config_guard import check_trusted_directory
from .approval_control import execute_approval


CONFIG = Path("/etc/mixu-wifi-v3/approved-usb")
STATE = Path("/run/mixu-wifi-v3")


def entry(args):

    if os.geteuid() != 0:
        raise PermissionError("Administrator required")

    if len(args) != 2:
        raise ValueError("Invalid argument count")

    iface, action = args

    validate_interface_name(iface)

    if action not in ("approve", "revoke"):
        raise ValueError("Invalid approval action")

    check_trusted_directory(CONFIG.parent, 0)
    check_trusted_directory(STATE.parent, 0)

    STATE.mkdir(mode=0o700, exist_ok=True)

    check_trusted_directory(STATE, 0)

    return execute_approval(
        iface,
        action,
        CONFIG,
        STATE,
        0
    )
