#!/usr/bin/env python3

import subprocess
import json
from collections import Counter


def split_fields(line):
    fields = []
    current = []
    escaped = False

    for char in line:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(char)

    fields.append("".join(current))
    return fields


def get_networks(iface):

    result = subprocess.run(
        [
            "/bin/nmcli",
            "-t", "--escape", "yes",
            "-f", "SSID,BSSID,CHAN,FREQ,SIGNAL,SECURITY",
            "device", "wifi", "list",
            "ifname", iface,
            "--rescan", "no"
        ],
        capture_output=True,
        text=True,
        timeout=10
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or "NetworkManager query failed"
        )

    networks = []

    for line in result.stdout.splitlines():

        fields = split_fields(line)

        if len(fields) != 6:
            continue

        ssid, bssid, channel, freq, signal, security = fields

        try:
            mhz = int(freq.split()[0])
            strength = int(signal)
            channel = int(channel)
        except (ValueError, IndexError):
            continue

        if 2400 <= mhz < 2500:
            band = "2.4 GHz"
        elif 4900 <= mhz < 5925:
            band = "5 GHz"
        elif 5925 <= mhz <= 7125:
            band = "6 GHz"
        else:
            band = "OTHER"

        networks.append({
            "ssid": ssid or "<HIDDEN>",
            "bssid": bssid.lower(),
            "channel": channel,
            "frequency": mhz,
            "band": band,
            "signal": strength,
            "security": security or "--"
        })

    return sorted(
        networks,
        key=lambda n: n["signal"],
        reverse=True
    )


def channel_distribution(networks, band):

    return dict(Counter(
        n["channel"]
        for n in networks
        if n["band"] == band
    ))


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        raise SystemExit("Usage: wifi_scanner.py INTERFACE")

    print(json.dumps(
        get_networks(sys.argv[1]),
        indent=4,
        ensure_ascii=False
    ))
