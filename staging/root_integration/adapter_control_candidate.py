#!/usr/bin/python3

import sys
import os
import re
import subprocess
from pathlib import Path

from .security_validator import validate_live
from .hardware_guard import identify_usb_wlan
from .approval_guard import parse_approvals
from .config_guard import read_trusted_config

from .operation_lock import operation_lock
from .identity_guard import capture_identity, verify_identity


IW = "/sbin/iw"
IP = "/sbin/ip"
NM = "/bin/nmcli"

PROTECTED = {"wlp2s0"}
CONFIG = Path("/etc/mixu-wifi-v3/approved-usb")
STATE = Path("/run/mixu-wifi-v3")


def run(*args, check=True):
    result = subprocess.run(
        args, capture_output=True,
        text=True, timeout=40,
        env={
            "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
            "LANG": "C",
            "LC_ALL": "C"
        },
        cwd="/",
        stdin=subprocess.DEVNULL,
        close_fds=True
    )

    if check and result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or result.stdout.strip()
            or "Command failed"
        )

    return result.stdout.strip()


def validate(iface):

    if iface in PROTECTED:
        raise RuntimeError("Internal WLAN protected")

    identity = identify_usb_wlan(iface)

    approved = parse_approvals(
        read_trusted_config(CONFIG)
    )

    if identity["usb_id"] not in approved:
        raise RuntimeError(
            "USB adapter not approved: "
            + identity["usb_id"]
        )

    return identity




def require_safe_adapter(iface):

    allowed, reason = validate_live(iface)

    if allowed is not True:
        raise RuntimeError(
            "Security protection: " + reason
        )

    return True


def info(iface):
    return run(IW, "dev", iface, "info")


def mode(iface):
    match = re.search(
        r"^\s*type\s+(\S+)",
        info(iface), re.MULTILINE
    )

    if not match:
        raise RuntimeError("Unknown wireless mode")

    return match.group(1)


def save_profile(iface):

    output = run(
        NM, "-t", "-f", "UUID,DEVICE",
        "connection", "show", "--active"
    )

    for line in output.splitlines():

        uuid, _, device = line.partition(":")

        if device == iface:
            (STATE / iface).write_text(uuid)
            return


def reconnect(iface, identity):

    verify_identity(iface, identity)

    profile = STATE / iface

    if profile.exists():
        uuid = profile.read_text().strip()

        verify_identity(iface, identity)
        run(
            NM, "--wait", "30",
            "connection", "up", "uuid",
            uuid, "ifname", iface
        )

        profile.unlink()
    else:
        verify_identity(iface, identity)
        run(
            NM, "--wait", "30",
            "device", "connect", iface
        )


def managed(iface, identity):

    verify_identity(iface, identity)

    verify_identity(iface, identity)
    run(IP, "link", "set", iface, "down")
    verify_identity(iface, identity)
    run(IW, "dev", iface, "set", "type", "managed")
    verify_identity(iface, identity)
    run(IP, "link", "set", iface, "up")
    verify_identity(iface, identity)
    run(NM, "device", "set", iface, "autoconnect", "no")
    verify_identity(iface, identity)
    run(NM, "device", "set", iface, "managed", "yes")

    if mode(iface) != "managed":
        raise RuntimeError("Managed verification failed")



def monitor(iface, identity):

    verify_identity(iface, identity)

    save_profile(iface)

    try:
        verify_identity(iface, identity)
        run(NM, "device", "disconnect", iface, check=False)
        verify_identity(iface, identity)
        run(NM, "device", "set", iface, "managed", "no")
        verify_identity(iface, identity)
        run(IP, "link", "set", iface, "down")
        verify_identity(iface, identity)
        run(IW, "dev", iface, "set", "type", "monitor")
        verify_identity(iface, identity)
        run(IP, "link", "set", iface, "up")

        if mode(iface) != "monitor":
            raise RuntimeError("Monitor verification failed")

    except Exception as error:

        try:
            verify_identity(iface, identity)
            managed(iface, identity)
        except Exception as recovery:
            raise RuntimeError(
                f"{error}; recovery failed: {recovery}"
            )

        raise RuntimeError(
            f"{error}; managed mode restored"
        )


def set_frequency(iface, frequency, identity):

    if mode(iface) != "monitor":
        raise RuntimeError(
            "Channel selection requires Monitor Mode"
        )

    if not frequency.isdigit():
        raise RuntimeError("Invalid frequency")

    phy = re.search(
        r"^\s*wiphy\s+(\d+)",
        info(iface), re.MULTILINE
    )

    if not phy:
        raise RuntimeError("PHY not found")

    output = run(IW, "phy", "phy" + phy.group(1), "info")

    allowed = False

    for line in output.splitlines():

        match = re.search(
            r"\*\s+(\d+(?:\.\d+)?)\s+MHz"
            r"\s+\[(\d+)\](.*)", line
        )

        if not match:
            continue

        if float(match.group(1)) != int(frequency):
            continue

        flags = match.group(3).lower()

        blocked = (
            "disabled", "radar detection",
            "no ir", "no-ir"
        )

        if any(flag in flags for flag in blocked):
            raise RuntimeError("Restricted channel")

        allowed = True
        break

    if not allowed:
        raise RuntimeError("Frequency not available")

    verify_identity(iface, identity)
    run(IW, "dev", iface, "set", "freq", frequency, "HT20")

    actual = info(iface)

    if not re.search(
        rf"\({frequency}\s+MHz\)", actual
    ):
        raise RuntimeError("Frequency verification failed")


def kismet_recovery(iface, identity):

    verify_identity(iface, identity)

    processes = run("/bin/ps", "-eo", "comm")

    if any(
        name.strip().startswith("kismet")
        for name in processes.splitlines()
    ):
        raise RuntimeError("Kismet processes still active")

    listeners = run(
        "/bin/ss", "-H", "-ltn",
        "sport = :2501"
    )

    if listeners:
        raise RuntimeError("Kismet port still occupied")

    if mode(iface) != "managed":
        raise RuntimeError("Original interface not managed")

    original = Path("/sys/class/net") / iface

    phy = (original / "phy80211").resolve(strict=True)
    device = (original / "device").resolve(strict=True)

    candidates = []

    for entry in Path("/sys/class/net").iterdir():

        if not re.fullmatch(r"kismon[0-9]+", entry.name):
            continue

        candidate_phy = entry / "phy80211"
        candidate_device = entry / "device"

        if not candidate_phy.exists():
            continue

        if not candidate_device.exists():
            continue

        if candidate_phy.resolve() != phy:
            continue

        if candidate_device.resolve() != device:
            continue

        if mode(entry.name) != "monitor":
            continue

        candidates.append(entry.name)

    if candidates:
        raise RuntimeError(
            "Virtual interface ownership unverified"
        )

    verify_identity(iface, identity)
    run(NM, "device", "set", iface, "autoconnect", "no")

    verify_identity(iface, identity)
    run(IP, "link", "set", iface, "up")

    verify_identity(iface, identity)
    run(NM, "device", "set", iface, "managed", "yes")

    if mode(iface) != "managed":
        raise RuntimeError("Recovery verification failed")

    for name in candidates:
        if (Path("/sys/class/net") / name).exists():
            raise RuntimeError("Virtual interface remains")

    print("[RECOVERY] Adapter restored:", iface)
    print("[RECOVERY] Removed:", len(candidates))
    print("[RECOVERY] Automatic connection disabled")


def main():

    if os.geteuid() != 0:
        raise RuntimeError("Administrator rights required")

    if len(sys.argv) not in (3, 4):
        raise RuntimeError("Invalid arguments")

    iface, action = sys.argv[1:3]

    expected_arguments = {
        "managed": 3,
        "monitor": 3,
        "frequency": 4,
        "kismet-recovery": 3
    }

    if action not in expected_arguments:
        raise RuntimeError("Invalid operation")

    if len(sys.argv) != expected_arguments[action]:
        raise RuntimeError("Invalid arguments")

    STATE.mkdir(mode=0o700, exist_ok=True)

    with operation_lock(STATE, 0):

        identity = validate(iface)

        require_safe_adapter(iface)

        verify_identity(iface, identity)


        if action == "managed":
            if mode(iface) != "managed":
                managed(iface, identity)


        elif action == "kismet-recovery" and len(sys.argv) == 3:
            kismet_recovery(iface, identity)

        elif action == "monitor":
            if mode(iface) != "monitor":
                monitor(iface, identity)

        elif action == "frequency" and len(sys.argv) == 4:
            set_frequency(iface, sys.argv[3], identity)

        else:
            raise RuntimeError("Invalid operation")

        print("[OK]", iface, mode(iface))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("[ERROR]", error)
        sys.exit(1)
