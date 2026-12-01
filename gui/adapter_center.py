from gui.adapter_selector import AdapterSelector
import tkinter as tk
from core.language import tr
from gui.live_language import LiveLanguage
from core.adapter_protection import get_smart_protection
from core.usb_approval import get_approved_usb, approval_status
from core.interface_classification import inspect_interface
from gui.hardware_manager import open_hardware_manager
from tkinter import ttk
import subprocess
import threading
import queue

from core.hardware import discover_adapters
from core.channels import get_channels, get_regulatory

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"
GRAY = "#64748B"
WHITE = "#E2E8F0"


def open_adapter_center(parent):

    win = tk.Toplevel(parent)
    live = LiveLanguage(win)

    live.title(
        "adapter.title",
        prefix="MIXU CYBERLINK - "
    )

    width = min(680, int(win.winfo_screenwidth() * .90))
    height = min(480, int(win.winfo_screenheight() * .85))

    win.geometry(f"{width}x{height}")
    win.configure(bg=BG)

    selected = tk.StringVar()
    frequency = tk.StringVar()
    device_text = tk.StringVar()
    event = tk.StringVar(value="[" + tr("common.ready") + "]")

    devices = {}
    frequencies = {}
    results = queue.Queue()
    busy = False

    cached_device = None
    cached_region = None
    event_kind = "ready"
    event_action = None

    def label(text="", variable=None, color=CYAN, size=11):
        widget = tk.Label(
            win, text=text,
            textvariable=variable,
            bg=BG, fg=color,
            font=("Monospace", size, "bold"),
            justify="left"
        )

        widget.pack(pady=3)
        return widget

    header = label(size=18)

    live.add(
        lambda: header.configure(
            text="CYBERLINK // " + tr("adapter.title")
        )
    )

    selector = AdapterSelector(
        win, textvariable=selected,
        state="readonly"
    )
    selector.pack(fill="x", padx=15, pady=5)

    label(variable=device_text, color=WHITE, size=10)

    mode_row = tk.Frame(win, bg=BG)
    mode_row.pack(fill="x", padx=15, pady=5)

    def execute(action, value=None):

        nonlocal busy, event_kind, event_action

        iface = selected.get()
        device = devices.get(iface)

        if busy or not device or device["protected"]:
            return

        args = [
            "/bin/pkexec",
            "/usr/local/bin/mixu-wifi-v3-control",
            iface, action
        ]

        if value is not None:
            args.append(str(value))

        busy = True

        event_kind = "working"
        event_action = action

        update_event_text()
        refresh()

        def worker():

            try:
                result = subprocess.run(
                    args, capture_output=True,
                    text=True, timeout=180
                )

                message = (
                    result.stdout.strip()
                    or result.stderr.strip()
                    or tr("adapter.failed")
                )

                results.put(
                    (result.returncode, message)
                )

            except Exception as error:
                results.put((1, str(error)))

        threading.Thread(
            target=worker, daemon=True
        ).start()

        win.after(200, check_result)

    def check_result():

        nonlocal busy, event_kind

        try:
            code, message = results.get_nowait()

        except queue.Empty:
            win.after(200, check_result)
            return

        busy = False
        event_kind = "result"

        event.set(message)

        event_label.configure(
            fg=GREEN if code == 0 else ORANGE
        )

        refresh()

    managed_btn = tk.Button(
        mode_row, text=tr("adapter.managed"),
        bg="#10382C", fg=GREEN,
        font=("Monospace", 12, "bold"),
        command=lambda: execute("managed")
    )
    managed_btn.pack(
        side="left", fill="x", expand=True, padx=4
    )

    monitor_btn = tk.Button(
        mode_row, text=tr("adapter.monitor"),
        bg=PANEL, fg=ORANGE,
        font=("Monospace", 12, "bold"),
        command=lambda: execute("monitor")
    )
    monitor_btn.pack(
        side="left", fill="x", expand=True, padx=4
    )

    frequency_label = label()

    live.text(
        frequency_label,
        "adapter.frequency"
    )

    channel_selector = ttk.Combobox(
        win, textvariable=frequency,
        state="readonly"
    )
    channel_selector.pack(fill="x", padx=15, pady=5)

    def apply_channel():

        value = frequencies.get(frequency.get())

        if value is not None:
            execute("frequency", value)

    apply_btn = tk.Button(
        win, text=tr("adapter.apply"),
        bg=PANEL, fg=CYAN,
        command=apply_channel
    )
    apply_btn.pack(pady=3)

    protected_label = label(color=GREEN)

    live.text(
        protected_label,
        "adapter.protected"
    )

    event_label = label(variable=event, color=GREEN, size=9)
    event_label.configure(wraplength=width - 30)

    def update_device_text():

        device = cached_device

        if device is None:
            device_text.set(tr("adapter.no_usb"))
            return

        current = device.get("type") or ""

        device_text.set(
            f'{device.get("product") or device["interface"]}\n'
            f'{tr("dashboard.driver")}: {device["driver"]}\n'
            f'{tr("dashboard.mode")}: {current.upper()}\n'
            f'{tr("dashboard.channel")}: {device.get("channel", "--")}\n'
            f'{tr("channel.region")}: {cached_region}'
        )

    def update_event_text():

        if event_kind == "ready":

            event.set(
                "[" + tr("common.ready") + "]"
            )

        elif event_kind == "working":

            keys = {
                "managed": "adapter.managed",
                "monitor": "adapter.monitor",
                "frequency": "adapter.frequency"
            }

            action_text = tr(
                keys.get(
                    event_action,
                    "adapter.working"
                )
            )

            event.set(
                "[" + tr("adapter.working") + "] "
                + action_text
            )

    def update_language():

        update_device_text()
        update_event_text()

    def refresh():

        nonlocal cached_device, cached_region

        devices.clear()

        for device in discover_adapters():

            if device.get("usb"):
                devices[device["interface"]] = device

        names = list(devices)
        selector["values"] = names

        if selected.get() not in names:
            selected.set(names[0] if names else "")

        device = devices.get(selected.get())

        cached_device = (
            dict(device)
            if device is not None
            else None
        )

        cached_region = None

        available = not busy and adapter_action_available(device)
        current = device.get("type") if device else ""

        managed_btn.config(
            state="normal" if available else "disabled"
        )

        monitor_btn.config(
            state="normal"
            if available and current != "monitor"
            else "disabled"
        )

        frequencies.clear()

        if device:

            reg = get_regulatory()

            cached_region = reg["country"]

            update_device_text()

            for channel in get_channels(
                device.get("wiphy", "")
            ):

                if (
                    channel["disabled"]
                    or channel["dfs"]
                    or channel["no_ir"]
                ):
                    continue

                mhz = int(channel["frequency"])

                name = (
                    f'{channel["band"]} | '
                    f'CH {channel["channel"]} | {mhz} MHz'
                )

                frequencies[name] = mhz

        else:
            update_device_text()

        channel_selector["values"] = list(frequencies)

        if frequency.get() not in frequencies:
            frequency.set(
                next(iter(frequencies), "")
            )

        apply_btn.config(
            state="normal"
            if available and current == "monitor"
            and frequencies else "disabled"
        )

        selector.config(
            state="disabled" if busy else "readonly"
        )

        channel_selector.config(
            state="disabled"
            if busy or current != "monitor"
            else "readonly"
        )

    selector.bind(
        "<<ComboboxSelected>>",
        lambda event: refresh()
    )

    footer = tk.Frame(win, bg=BG)
    footer.pack(pady=5)

    from gui.adaptive_layout import prioritize_footer, compact_text
    prioritize_footer(win, footer)
    compact_text(win)

    refresh_btn = tk.Button(
        footer,
        bg=PANEL, fg=CYAN,
        command=refresh
    )

    refresh_btn.pack(side="left", padx=5)

    live.text(
        refresh_btn, "common.refresh"
    )

    hardware_btn = tk.Button(
        footer,
        bg=PANEL, fg=CYAN,
        command=lambda: open_hardware_manager(win)
    )

    hardware_btn.pack(side="left", padx=5)

    live.text(hardware_btn, "hardware.title")

    def close():
        if not busy:
            win.destroy()

    close_btn = tk.Button(
        footer,
        bg=PANEL, fg=ORANGE,
        command=close
    )

    close_btn.pack(side="left", padx=5)

    live.text(
        close_btn, "common.close"
    )

    live.text(
        managed_btn, "adapter.managed"
    )

    live.text(
        monitor_btn, "adapter.monitor"
    )

    live.text(
        apply_btn, "adapter.apply"
    )

    live.add(update_language)

    win.protocol("WM_DELETE_WINDOW", close)

    refresh()


def adapter_action_available(device):

    if not device or not device.get("usb"):
        return False

    if device.get("protected"):
        return False

    try:

        protected = get_smart_protection()
        approved = get_approved_usb()

        if protected is None or approved is None:
            return False

        iface = device["interface"]

        if iface in protected:
            return False

        if inspect_interface(iface) == "auxiliary":
            return False

        return approval_status(
            device, approved
        ) == "approved"

    except Exception:
        return False
