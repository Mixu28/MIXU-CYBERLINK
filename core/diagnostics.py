#!/usr/bin/env python3

import platform
import sys
import os
import shutil
import json
from datetime import datetime
from pathlib import Path

from core.hardware import discover_adapters, run
from core.channels import get_regulatory
from core.event_logger import get_routes


def memory_info():

    try:
        values = {}

        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, value = line.partition(":")
            values[key] = int(value.split()[0])

        return {
            "total_mib": values["MemTotal"] // 1024,
            "available_mib": values["MemAvailable"] // 1024
        }

    except (OSError, ValueError, KeyError):
        return {}


def collect_diagnostics():

    devices = discover_adapters()
    reg = get_regulatory()
    routes = get_routes()

    checks = []

    def add(name, status, detail=""):
        checks.append({
            "name": name,
            "status": status,
            "detail": detail
        })

    add(
        "Python Runtime",
        "PASS" if sys.version_info >= (3, 10)
        else "WARN",
        platform.python_version()
    )

    add(
        "WLAN Hardware",
        "PASS" if devices else "FAIL",
        f"{len(devices)} adapter(s)"
    )

    nm = run(
        "/bin/systemctl", "is-active",
        "NetworkManager"
    )

    add(
        "NetworkManager",
        "PASS" if nm == "active" else "WARN",
        nm or "UNKNOWN"
    )

    for device in devices:

        name = device["interface"]

        add(
            f"Adapter: {name}",
            "PASS",
            f'{device.get("driver", "unknown")} | '
            f'{device.get("type", "unknown")}'
        )

    protected = [
        d["interface"]
        for d in devices
        if d.get("protected")
    ]

    add(
        "Internal WLAN classification",
        "PASS" if protected else "WARN",
        ", ".join(protected) or "None detected"
    )

    add(
        "Default routes",
        "PASS" if routes else "WARN",
        str(routes)
    )

    add(
        "Regulatory domain",
        "PASS" if reg["country"] == "DE"
        else "WARN",
        f'{reg["country"]} | {reg["domain"]}'
    )

    for tool in (
        "iw", "ip", "nmcli", "pkexec",
        "wireshark", "kismet",
        "ethtool", "rfkill", "lsusb"
    ):

        executable = shutil.which(tool)

        add(
            tool,
            "PASS" if executable else "MISSING",
            executable or "Not installed"
        )

    return {
        "timestamp": datetime.now().isoformat(),
        "system": {
            "os": platform.platform(),
            "kernel": platform.release(),
            "architecture": platform.machine(),
            "python": platform.python_version(),
            "cpu_threads": os.cpu_count(),
            "memory": memory_info()
        },
        "regulatory": reg,
        "routes": routes,
        "checks": checks
    }


def format_report(report):

    lines = [
        "MIXU WiFi Control Center V3.0",
        "SYSTEM DIAGNOSTICS REPORT",
        report["timestamp"],
        "",
        "=== SYSTEM ==="
    ]

    for key, value in report["system"].items():
        lines.append(f"{key}: {value}")

    lines.append("\n=== DIAGNOSTICS ===")

    for check in report["checks"]:
        lines.append(
            f'[{check["status"]}] '
            f'{check["name"]}: '
            f'{check["detail"]}'
        )

    return "\n".join(lines)


if __name__ == "__main__":
    print(json.dumps(
        collect_diagnostics(),
        indent=4,
        ensure_ascii=False
    ))
