#!/usr/bin/python3

import sys
import os
import re
import subprocess
from pathlib import Path

IW = "/sbin/iw"
IP = "/sbin/ip"
NM = "/bin/nmcli"

PROTECTED = {"wlp2s0"}
CONFIG = Path("/etc/mixu-wifi-v3/approved-usb")
STATE = Path("/run/mixu-wifi-v3")


def run(*args, check=True):
    result = subprocess.run(
        args, capture_output=True,
        text=True, timeout=40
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

    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,15}", iface):
        raise RuntimeError("Invalid interface")

    device = Path("/sys/class/net") / iface / "device"

    if not device.exists():
        raise RuntimeError("Adapter not found")

    device = device.resolve()
    approved = set(CONFIG.read_text().split())

    for parent in (device, *device.parents):

        vendor = parent / "idVendor"
        product = parent / "idProduct"

        if vendor.exists() and product.exists():
            usb_id = (
                vendor.read_text().strip() + ":" +
                product.read_text().strip()
            )

            if usb_id not in approved:
                raise RuntimeError(
                    "USB adapter not approved: " + usb_id
                )

            return

    raise RuntimeError("Non-USB adapter protected")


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


def reconnect(iface):

    profile = STATE / iface

    if profile.exists():
        uuid = profile.read_text().strip()

        run(
            NM, "--wait", "30",
            "connection", "up", "uuid",
            uuid, "ifname", iface
        )

        profile.unlink()
    else:
        run(
            NM, "--wait", "30",
            "device", "connect", iface
        )


def managed(iface):

    run(IP, "link", "set", iface, "down")
    run(IW, "dev", iface, "set", "type", "managed")
    run(IP, "link", "set", iface, "up")
    run(NM, "device", "set", iface, "managed", "yes")

    if mode(iface) != "managed":
        raise RuntimeError("Managed verification failed")

    reconnect(iface)


def monitor(iface):

    save_profile(iface)

    try:
        run(NM, "device", "disconnect", iface, check=False)
        run(NM, "device", "set", iface, "managed", "no")
        run(IP, "link", "set", iface, "down")
        run(IW, "dev", iface, "set", "type", "monitor")
        run(IP, "link", "set", iface, "up")

        if mode(iface) != "monitor":
            raise RuntimeError("Monitor verification failed")

    except Exception as error:

        try:
            managed(iface)
        except Exception as recovery:
            raise RuntimeError(
                f"{error}; recovery failed: {recovery}"
            )

        raise RuntimeError(
            f"{error}; managed mode restored"
        )


def set_frequency(iface, frequency):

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

    run(IW, "dev", iface, "set", "freq", frequency, "HT20")

    actual = info(iface)

    if not re.search(
        rf"\({frequency}\s+MHz\)", actual
    ):
        raise RuntimeError("Frequency verification failed")


def kismet_recovery(iface):

    validate(iface)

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

    for name in candidates:
        run(IW, "dev", name, "del")

    run(NM, "device", "set", iface, "autoconnect", "no")
    run(IP, "link", "set", iface, "up")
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

    validate(iface)

    STATE.mkdir(mode=0o700, exist_ok=True)

    if action == "managed":
        if mode(iface) != "managed":
            managed(iface)
        else:
            reconnect(iface)

    elif action == "kismet-recovery" and len(sys.argv) == 3:
        kismet_recovery(iface)

    elif action == "monitor":
        if mode(iface) != "monitor":
            monitor(iface)

    elif action == "frequency" and len(sys.argv) == 4:
        set_frequency(iface, sys.argv[3])

    else:
        raise RuntimeError("Invalid operation")

    print("[OK]", iface, mode(iface))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("[ERROR]", error)
        sys.exit(1)
