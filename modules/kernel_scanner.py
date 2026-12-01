#!/usr/bin/env python3

import subprocess
import re
import json


def frequency_info(mhz):

    if mhz == 2484:
        return "2.4 GHz", 14

    if 2412 <= mhz <= 2472:
        return "2.4 GHz", (mhz - 2407) // 5

    if 5000 <= mhz < 5925:
        return "5 GHz", (mhz - 5000) // 5

    if mhz == 5935:
        return "6 GHz", 2

    if 5955 <= mhz <= 7115:
        return "6 GHz", (mhz - 5950) // 5

    return "OTHER", 0


def parse_scan(text):

    networks = []

    for block in re.split(r"(?m)^BSS ", text)[1:]:

        freq = re.search(
            r"(?m)^\s+freq:\s+([\d.]+)", block
        )

        signal = re.search(
            r"(?m)^\s+signal:\s+(-?[\d.]+)\s+dBm",
            block
        )

        ssid = re.search(
            r"(?m)^[ \t]+SSID:[ \t]*(.*)$",
            block
        )

        age = re.search(
            r"last seen:\s+(\d+)\s+ms ago",
            block
        )

        if not freq:
            continue

        mhz = int(float(freq.group(1)))
        band, channel = frequency_info(mhz)

        bssid = re.match(
            r"([0-9a-fA-F:]{17})", block
        )

        networks.append({
            "bssid": (
                bssid.group(1).lower()
                if bssid else None
            ),
            "ssid": (
                ssid.group(1).strip()
                if ssid else ""
            ) or "<HIDDEN>",

            "channel": channel,
            "frequency": mhz,
            "band": band,

            "rssi": (
                float(signal.group(1))
                if signal else None
            ),

            "age_ms": (
                int(age.group(1))
                if age else None
            ),

            "source": "KERNEL CACHE"
        })

    return sorted(
        networks,
        key=lambda n: (
            n["rssi"] is not None,
            n["rssi"] if n["rssi"] is not None else -200
        ),
        reverse=True
    )


def get_kernel_networks(iface):

    result = subprocess.run(
        ["/usr/sbin/iw", "dev", iface, "scan", "dump"],
        capture_output=True,
        text=True,
        timeout=10
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or "Kernel cache query failed"
        )

    return parse_scan(result.stdout)


if __name__ == "__main__":

    import sys

    if len(sys.argv) != 2:
        raise SystemExit(
            "Usage: kernel_scanner.py INTERFACE"
        )

    print(json.dumps(
        get_kernel_networks(sys.argv[1]),
        indent=4,
        ensure_ascii=False
    ))
