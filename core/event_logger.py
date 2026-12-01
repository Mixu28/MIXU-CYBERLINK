#!/usr/bin/env python3

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import subprocess
import json

from core.paths import LOG_DIR, ARCHIVE_DIR
LOG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)

LOG_FILE = LOG_DIR / "mixu_v3.log"

logger = logging.getLogger("MIXU")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8"
    )

    handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))

    logger.addHandler(handler)

previous = None
previous_routes = None


def info(message):
    logger.info(message)


def warning(message):
    logger.warning(message)


def error(message):
    logger.error(message)


def get_routes():
    try:
        result = subprocess.run(
            ["/sbin/ip", "-j", "route",
             "show", "default"],
            capture_output=True,
            text=True,
            timeout=3,
            check=True
        )

        routes = json.loads(result.stdout)

        return sorted(
            (
                r.get("dev", ""),
                r.get("gateway", ""),
                r.get("metric", 0)
            )
            for r in routes
        )

    except Exception:
        return None


def observe(devices):
    global previous, previous_routes

    current = {
        d["interface"]: {
            "driver": d.get("driver", ""),
            "mode": d.get("type", ""),
            "channel": d.get("channel", ""),
            "ipv4": tuple(d.get("ipv4", []))
        }
        for d in devices
    }

    if previous is None:

        for iface, data in current.items():
            info(
                f"Adapter detected: {iface} "
                f"| {data['driver']} "
                f"| {data['mode']}"
            )

    else:

        for iface in current.keys() - previous.keys():
            info(f"Adapter connected: {iface}")

        for iface in previous.keys() - current.keys():
            warning(f"Adapter removed: {iface}")

        for iface in current.keys() & previous.keys():

            for key in ("mode", "channel", "ipv4"):

                old = previous[iface][key]
                new = current[iface][key]

                if old != new:
                    info(
                        f"{iface} | {key}: "
                        f"{old} -> {new}"
                    )

    previous = current

    routes = get_routes()

    if routes is not None:

        if routes != previous_routes:
            info(f"Default routes changed: {routes}")

        previous_routes = routes


def read_log(limit=500):

    if not LOG_FILE.exists():
        return ""

    with LOG_FILE.open(
        "r", encoding="utf-8", errors="replace"
    ) as f:
        return "".join(f.readlines()[-limit:])


# === CYBERLINK LOG MANAGEMENT V1.0 ===

import os
import tempfile
import zipfile
from datetime import datetime
from uuid import uuid4


def _log_handler():

    for item in logger.handlers:
        if isinstance(item, RotatingFileHandler):
            if Path(item.baseFilename) == LOG_FILE:
                return item

    raise RuntimeError("Event log handler unavailable")


def _event_files():

    h = _log_handler()

    return [
        path for path in [
            LOG_FILE,
            *[
                LOG_FILE.with_name(
                    LOG_FILE.name + "." + str(i)
                )
                for i in range(1, h.backupCount + 1)
            ]
        ]
        if path.is_file()
    ]


def log_storage():

    h = _log_handler()
    h.acquire()

    try:
        h.flush()
        files = _event_files()

        used = sum(p.stat().st_size for p in files)
        maximum = h.maxBytes * (h.backupCount + 1)

        return {
            "bytes": used,
            "max_bytes": maximum,
            "files": len(files),
            "rotation": h.maxBytes > 0,
            "backup_count": h.backupCount
        }

    finally:
        h.release()


def archive_logs():

    h = _log_handler()
    h.acquire()

    temporary = None

    try:
        h.flush()

        directory = ARCHIVE_DIR
        directory.mkdir(mode=0o700, exist_ok=True)

        stamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        destination = directory / (
            "MIXU_EVENTS_" + stamp
            + "_" + uuid4().hex[:8] + ".zip"
        )

        fd, name = tempfile.mkstemp(
            prefix=".events_",
            suffix=".tmp",
            dir=directory
        )

        os.close(fd)
        temporary = Path(name)

        with zipfile.ZipFile(
            temporary,
            "w",
            compression=zipfile.ZIP_DEFLATED
        ) as archive:

            for path in _event_files():
                archive.write(
                    path, arcname=path.name
                )

        with zipfile.ZipFile(temporary, "r") as archive:

            if archive.testzip() is not None:
                raise RuntimeError(
                    "Archive verification failed"
                )

        temporary.replace(destination)

        return destination

    finally:

        try:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        finally:
            h.release()


def clear_logs(archive_first=True):

    h = _log_handler()
    h.acquire()

    try:
        h.flush()

        archive = (
            archive_logs()
            if archive_first else None
        )

        # Close only the event log stream.
        if h.stream is not None:
            h.stream.close()
            h.stream = None

        # Reset the active event log.
        with LOG_FILE.open("w", encoding="utf-8"):
            pass

        # Remove only known rotated event logs.
        for i in range(1, h.backupCount + 1):

            path = LOG_FILE.with_name(
                LOG_FILE.name + "." + str(i)
            )

            path.unlink(missing_ok=True)

        logger.info("Event log cleared")

        return archive

    finally:
        h.release()

