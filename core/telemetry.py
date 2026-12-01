#!/usr/bin/env python3

import time
import re
from pathlib import Path
from core.hardware import run

previous = {}


def read_counter(iface, counter):
    path = Path("/sys/class/net") / iface / "statistics" / counter

    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def get_signal(iface):
    output = run("/sbin/iw", "dev", iface, "link")

    match = re.search(
        r"signal:\s*(-?\d+(?:\.\d+)?)\s*dBm",
        output
    )

    return float(match.group(1)) if match else None


def get_link_info(iface):
    output = run("/sbin/iw", "dev", iface, "link")
    result = {}

    for line in output.splitlines():
        line = line.strip()

        for key in ("SSID", "freq", "signal",
                    "rx bitrate", "tx bitrate"):

            if line.startswith(key + ":"):
                result[key] = line.split(":", 1)[1].strip()

    return result


def get_traffic(iface):
    rx = read_counter(iface, "rx_bytes")
    tx = read_counter(iface, "tx_bytes")
    now = time.monotonic()

    if rx is None or tx is None:
        previous.pop(iface, None)
        return None, None

    old = previous.get(iface)
    previous[iface] = (now, rx, tx)

    if old is None:
        return None, None

    elapsed = now - old[0]

    if elapsed <= 0 or rx < old[1] or tx < old[2]:
        return None, None

    rx_rate = (rx - old[1]) * 8 / elapsed / 1_000_000
    tx_rate = (tx - old[2]) * 8 / elapsed / 1_000_000

    return rx_rate, tx_rate
