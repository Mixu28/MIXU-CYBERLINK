"""MIXU CYBERLINK - Automatic update settings."""

import json
import os
import time
import tempfile
import math

from core.paths import CONFIG_DIR

SETTINGS = CONFIG_DIR / "update-settings.json"

CHECK_INTERVAL = 86400


def defaults():

    return {
        "automatic_check": False,
        "last_check": 0
    }


def load_settings():

    try:
        data = json.loads(
            SETTINGS.read_text(encoding="utf-8")
        )

        enabled = data.get("automatic_check", False)
        last = data.get("last_check", 0)

        if type(enabled) is not bool:
            return defaults()

        if type(last) not in (int, float):
            return defaults()

        if not math.isfinite(last) or last < 0:
            return defaults()

        return {
            "automatic_check": enabled,
            "last_check": last
        }

    except (OSError, ValueError, TypeError, AttributeError):

        return defaults()


def save_settings(data):

    SETTINGS.parent.mkdir(
        mode=0o700,
        parents=True,
        exist_ok=True
    )

    fd, name = tempfile.mkstemp(
        prefix=".update-settings-",
        dir=SETTINGS.parent
    )

    try:

        with os.fdopen(fd, "w", encoding="utf-8") as output:

            json.dump(data, output, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())

        os.replace(name, SETTINGS)

    finally:

        if os.path.exists(name):
            os.unlink(name)


def set_automatic_check(enabled):

    data = load_settings()
    data["automatic_check"] = bool(enabled)

    save_settings(data)


def automatic_check_due(now=None):

    data = load_settings()

    if not data["automatic_check"]:
        return False

    if now is None:
        now = time.time()

    last = data["last_check"]

    if last > now:
        return True

    return now - last >= CHECK_INTERVAL


def record_check():

    data = load_settings()
    data["last_check"] = time.time()

    save_settings(data)
