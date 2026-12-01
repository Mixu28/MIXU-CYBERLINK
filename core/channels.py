#!/usr/bin/env python3

import re
import json

from core.hardware import run, discover_adapters


def get_regulatory():
    output = run("/sbin/iw", "reg", "get")

    match = re.search(
        r"country\s+(\w{2}):\s*(\S+)",
        output
    )

    if not match:
        return {
            "country": "UNKNOWN",
            "domain": "UNKNOWN"
        }

    country, domain = match.groups()

    names = {
        "DE": "Germany",
        "CN": "China",
        "00": "World",
        "98": "Intersection",
        "99": "Custom"
    }

    return {
        "country": country,
        "domain": domain,
        "description": names.get(country, country)
    }


def get_channels(wiphy):
    if not str(wiphy).isdigit():
        return []

    output = run(
        "/sbin/iw", "phy",
        f"phy{wiphy}", "info"
    )

    channels = []

    for line in output.splitlines():

        match = re.search(
            r"\*\s+(\d+(?:\.\d+)?)\s+MHz"
            r"\s+\[(\d+)\](.*)",
            line
        )

        if not match:
            continue

        frequency = float(match.group(1))
        channel = int(match.group(2))
        flags = match.group(3).lower()

        if frequency < 2500:
            band = "2.4 GHz"
        elif 4900 <= frequency < 5925:
            band = "5 GHz"
        elif 5925 <= frequency <= 7125:
            band = "6 GHz"
        else:
            band = "OTHER"

        power = re.search(
            r"(-?\d+(?:\.\d+)?)\s+dbm",
            flags
        )

        channels.append({
            "channel": channel,
            "frequency": frequency,
            "band": band,
            "disabled": "disabled" in flags,
            "dfs": "radar detection" in flags,
            "no_ir": "no ir" in flags or "no-ir" in flags,
            "max_dbm": (
                float(power.group(1))
                if power else None
            ),
            "flags": flags.strip()
        })

    return channels


if __name__ == "__main__":

    result = {
        "regulatory": get_regulatory(),
        "adapters": []
    }

    for device in discover_adapters():

        channels = get_channels(
            device.get("wiphy", "")
        )

        result["adapters"].append({
            "interface": device["interface"],
            "driver": device["driver"],
            "protected": device["protected"],
            "channels": channels
        })

    print(json.dumps(result, indent=4))
