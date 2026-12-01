import os
import grp
import shutil
import signal
import subprocess
from pathlib import Path

from core.event_logger import info, warning, error

BASE = Path(__file__).resolve().parents[1]
from core.paths import LOG_DIR
LOG = LOG_DIR / "kismet_console.log"

WEBUI = "http://127.0.0.1:2501/"

process = None


def version():

    executable = shutil.which("kismet")

    if not executable:
        return "NOT INSTALLED"

    result = subprocess.run(
        [executable, "--version"],
        capture_output=True,
        text=True,
        timeout=5
    )

    return result.stdout.strip()


def group_active():

    try:
        gid = grp.getgrnam("kismet").gr_gid
        return gid in os.getgroups() or gid == os.getgid()
    except KeyError:
        return False



def check_components():

    helpers = {
        "KISMET": "kismet",
        "WIFI": "kismet_cap_linux_wifi",
        "BT": "kismet_cap_linux_bluetooth",
        "USB WIFI": "kismet_cap_usbwifi",
        "RTL433": "kismet_cap_sdr_rtl433",
        "ADS-B": "kismet_cap_sdr_rtladsb",
        "AIS": "kismet_cap_sdr_rtlais",
        "LORA": "kismet_cap_lorapipe",
        "HALOW": "kismet_cap_mm8108_halow"
    }

    result = {}

    for name, executable in helpers.items():

        path = shutil.which(executable)

        result[name] = {
            "available": bool(path),
            "path": path or "NOT FOUND"
        }

    return result


def listeners():

    result = subprocess.run(
        ["ss", "-H", "-ltn", "sport = :2501"],
        capture_output=True,
        text=True,
        timeout=3,
        check=True
    )

    return [
        line.split()[3]
        for line in result.stdout.splitlines()
        if len(line.split()) >= 4
    ]


def status():

    addresses = listeners()

    if process is not None:

        code = process.poll()

        if code is None:

            if addresses == ["127.0.0.1:2501"]:
                return "RUNNING"

            if addresses:
                return "UNSAFE BIND"

            return "STARTING"

        if code != 0:
            return f"EXITED ({code})"

    if addresses:
        return "EXTERNAL SERVER"

    return "STOPPED"


def start():

    global process

    if os.geteuid() == 0:
        raise RuntimeError("Do not start as root")

    if not group_active():
        raise RuntimeError("Kismet group not active")

    if process is not None and process.poll() is None:
        return

    if listeners():
        raise RuntimeError("Port 2501 already occupied")

    config = Path("/etc/kismet/kismet_site.conf")

    if not config.exists():
        raise RuntimeError("Local configuration missing")

    settings = {}

    for line in config.read_text().splitlines():
        if line.strip().startswith("#"):
            continue

        key, sep, value = line.partition("=")

        if sep:
            settings[key.strip()] = value.strip()

    required = {
        "httpd_bind_address": "127.0.0.1",
        "httpd_port": "2501",
        "remote_capture_enabled": "false",
        "server_announce": "false"
    }

    for key, value in required.items():
        if settings.get(key) != value:
            raise RuntimeError("Invalid setting: " + key)

    executable = shutil.which("kismet")

    if not executable:
        raise RuntimeError("Kismet not installed")

    LOG.parent.mkdir(mode=0o700, exist_ok=True)

    with LOG.open("w", encoding="utf-8") as output:

        process = subprocess.Popen(
            [
                executable,
                "--no-ncurses",
                "--no-logging"
            ],
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            stdin=subprocess.DEVNULL
        )

    info(f"Kismet start requested | PID {process.pid}")


def stop():

    global process

    if process is None or process.poll() is not None:
        return

    process.send_signal(signal.SIGINT)

    try:
        process.wait(timeout=10)

    except subprocess.TimeoutExpired:

        warning("Kismet graceful stop timed out")
        process.terminate()

        try:
            process.wait(timeout=5)

        except subprocess.TimeoutExpired:
            error("Kismet could not be stopped")
            raise RuntimeError("Kismet stop failed")

    info("Kismet process stopped")
    process = None


def read_log():

    if not LOG.exists():
        return "NO SERVER LOG"

    with LOG.open("rb") as f:

        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - 65536))

        return f.read().decode(
            "utf-8", errors="replace"
        )
