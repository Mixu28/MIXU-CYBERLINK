from gui.adapter_selector import AdapterSelector
from core.language import language, tr
from gui.language_switch import create_language_switch
#!/usr/bin/env python3

import tkinter as tk
from tkinter import ttk
from collections import deque
from datetime import datetime

from core.hardware import discover_adapters
from gui.channel_center import open_channel_center
from gui.adapter_center import open_adapter_center
from gui.scanner_center import open_scanner_center
from gui.tools_center import open_tools_center
from gui.system_center import open_system_center
from core.event_logger import observe, info, error
from core.telemetry import get_link_info, get_traffic

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"
GRAY = "#64748B"
WHITE = "#E2E8F0"

root = tk.Tk()
root.title("MIXU CYBERLINK V3.0 PROFESSIONAL")
screen_w = root.winfo_screenwidth()
screen_h = root.winfo_screenheight()

window_w = min(1000, int(screen_w * 0.90))
window_h = min(720, int(screen_h * 0.85))

root.geometry(f"{window_w}x{window_h}")
root.minsize(480, 320)
root.configure(bg=BG)

history = {}
adapters = {}

selected = tk.StringVar()
status = tk.StringVar(value=tr("dashboard.initializing"))
hardware_text = tk.StringVar()
signal_text = tk.StringVar(value="-- dBm")
rx_text = tk.StringVar(value="-- Mbit/s")
tx_text = tk.StringVar(value="-- Mbit/s")
internal_text = tk.StringVar()


def label(parent, text="", variable=None,
          size=11, color=WHITE, bg=PANEL):

    return tk.Label(
        parent,
        text=text,
        textvariable=variable,
        font=("Monospace", size, "bold"),
        fg=color,
        bg=bg,
        justify="left"
    )


translated_variables = {}


def lang_var(key):

    if key not in translated_variables:
        translated_variables[key] = tk.StringVar(
            master=root,
            value=tr(key)
        )

    return translated_variables[key]


def update_language():

    for key, variable in translated_variables.items():
        variable.set(tr(key))


language.subscribe(update_language)


def panel(parent=root, compact=False):
    frame = tk.Frame(
        parent,
        bg=PANEL,
        highlightbackground="#234455",
        highlightthickness=1
    )
    if compact:
        frame.pack(side="left", fill="both",
                   expand=True, padx=4, pady=2)
    else:
        frame.pack(fill="x", padx=8, pady=2)
    return frame


header = tk.Frame(root, bg=BG)
header.pack(fill="x", padx=8, pady=(3, 0))

flags = create_language_switch(
    header,
    on_error=lambda msg: status.set(
        "[" + tr("common.error") + "] " + msg
    )
)

flags.pack(side="right", padx=(4, 0))

label(header, "MIXU CYBERLINK V3.0",
      size=16, color=CYAN, bg=BG).pack(
          side="left", expand=True
      )

label(root, variable=lang_var("app.subtitle"),
      size=11, color=CYAN, bg=BG).pack()

navigation = tk.Frame(root, bg=BG)
navigation.pack(pady=2)

tk.Button(
    navigation,
    textvariable=lang_var("nav.channel"),
    command=lambda: open_channel_center(root),
    bg=PANEL, fg=CYAN,
    font=("Monospace", 10, "bold")
).pack(side="left", padx=4)

tk.Button(
    navigation,
    textvariable=lang_var("nav.adapter"),
    command=lambda: open_adapter_center(root),
    bg=PANEL, fg=CYAN,
    font=("Monospace", 10, "bold")
).pack(side="left", padx=4)



tk.Button(
    navigation,
    textvariable=lang_var("nav.scanner"),
    command=lambda: open_scanner_center(root),
    bg=PANEL,
    fg=CYAN,
    font=("Monospace", 10, "bold")
).pack(side="left", padx=4)

tk.Button(
    navigation,
    textvariable=lang_var("nav.tools"),
    command=lambda: open_tools_center(root),
    bg=PANEL, fg=CYAN,
    font=("Monospace", 10, "bold")
).pack(side="left", padx=4)

tk.Button(
    navigation,
    textvariable=lang_var("nav.system"),
    command=lambda: open_system_center(root),
    bg=PANEL, fg=GREEN,
    font=("Monospace", 10, "bold")
).pack(side="left", padx=4)

selector_panel = panel()

label(selector_panel, variable=lang_var("dashboard.adapter"),
      color=CYAN).pack(anchor="w", padx=8, pady=2)

selector = AdapterSelector(
    selector_panel,
    textvariable=selected,
    state="readonly",
    font=("Monospace", 12)
)
selector.pack(fill="x", padx=12, pady=(0, 3))

dashboard_row = tk.Frame(root, bg=BG)
dashboard_row.pack(fill="x", padx=4)

hardware_panel = panel(dashboard_row, compact=True)

label(hardware_panel, variable=lang_var("dashboard.hardware"),
      color=CYAN).pack(anchor="w", padx=8, pady=2)

label(hardware_panel,
      variable=hardware_text,
      size=10).pack(anchor="w", padx=8, pady=2)

signal_panel = panel(dashboard_row, compact=True)

label(signal_panel, variable=lang_var("dashboard.signal"),
      color=CYAN).pack(anchor="w", padx=8, pady=2)

signal_label = label(
    signal_panel,
    variable=signal_text,
    size=18,
    color=GREEN
)
signal_label.pack(anchor="w", padx=12)

signal_bar = tk.Canvas(
    signal_panel,
    height=9,
    bg="#263746",
    highlightthickness=0
)
signal_bar.pack(fill="x", padx=8, pady=3)

traffic_panel = panel()

label(traffic_panel, variable=lang_var("dashboard.traffic"),
      color=CYAN).pack(anchor="w", padx=8, pady=2)

rates = tk.Frame(traffic_panel, bg=PANEL)
rates.pack(fill="x", padx=12)

rx_box = tk.Frame(rates, bg=PANEL)
rx_box.pack(side="left", expand=True, fill="x")

tx_box = tk.Frame(rates, bg=PANEL)
tx_box.pack(side="left", expand=True, fill="x")

label(rx_box, variable=lang_var("dashboard.rx"),
      color=CYAN).pack()

label(rx_box, variable=rx_text,
      size=15, color=CYAN).pack()

label(tx_box, variable=lang_var("dashboard.tx"),
      color=GREEN).pack()

label(tx_box, variable=tx_text,
      size=15, color=GREEN).pack()

graph = tk.Canvas(
    traffic_panel,
    height=65,
    bg=BG,
    highlightthickness=0
)
graph.pack(fill="x", padx=8, pady=3)

protected_panel = panel()

label(protected_panel, variable=lang_var("dashboard.protected"),
      color=GREEN).pack(anchor="w", padx=8, pady=2)

label(protected_panel,
      variable=internal_text,
      size=10).pack(anchor="w", padx=12, pady=(0, 3))

label(root, variable=status, size=10,
      color=GREEN, bg=BG).pack(pady=2)


def draw_graph(iface):
    graph.delete("all")

    width = max(graph.winfo_width(), 100)
    height = max(graph.winfo_height(), 30)

    data = list(history.get(iface, []))

    peak = max(
        [1.0] +
        [max(rx, tx) for rx, tx in data]
    )

    for i in range(5):
        y = 12 + i * (height - 24) / 4

        graph.create_line(
            55, y, width - 8, y,
            fill="#234455"
        )

        graph.create_text(
            25, y,
            text=f"{peak * (1-i/4):.1f}",
            fill=GRAY,
            font=("Monospace", 8)
        )

    for index, color in ((0, CYAN), (1, GREEN)):
        points = []

        for i, sample in enumerate(data):
            x = 55 + i * (width - 63) / 59
            y = height - 12 - (
                sample[index] / peak
            ) * (height - 24)

            points.extend((x, y))

        if len(points) >= 4:
            graph.create_line(
                *points,
                fill=color,
                width=2
            )


def refresh():
    global adapters

    devices = discover_adapters()
    adapters = {
        device["interface"]: device
        for device in devices
    }

    names = list(adapters)

    selector["values"] = names

    if selected.get() not in names:
        external = [
            d["interface"] for d in devices
            if d.get("usb")
        ]

        selected.set(
            external[0] if external
            else names[0] if names
            else ""
        )

    protected = [
        f'{d["interface"]} | {d["driver"]} | '
        f'{", ".join(d["ipv4"]) or tr("common.no_ip")}'
        for d in devices if d["protected"]
    ]

    internal_text.set(
        "\n".join(protected) or tr("common.not_detected")
    )

    iface = selected.get()
    device = adapters.get(iface)

    for name in list(history):
        if name not in adapters:
            history.pop(name, None)

    traffic = {}

    for name in names:
        rx, tx = get_traffic(name)
        traffic[name] = (rx, tx)

        if rx is not None and tx is not None:
            history.setdefault(
                name, deque(maxlen=60)
            ).append((rx, tx))

    if not device:
        hardware_text.set(tr("dashboard.no_adapter"))
        signal_text.set("-- dBm")
        rx_text.set("-- Mbit/s")
        tx_text.set("-- Mbit/s")
        signal_bar.delete("all")
        graph.delete("all")
        return

    link = get_link_info(iface)

    usb = device.get("usb_id") or tr("common.internal")
    driver = device.get("driver") or tr("common.unknown")
    connected = bool(link.get("SSID"))

    ip = ", ".join(device["ipv4"]) or tr("common.no_ip")

    if connected:
        link_status = tr("dashboard.connected")
    elif device.get("usb") and device.get("type") == "managed":
        link_status = tr("dashboard.scanner")
    else:
        link_status = tr("dashboard.disconnected")

    fields = [
        (tr("dashboard.interface"), iface),
        (tr("dashboard.driver"), driver),
        ("USB ID", usb),
        (tr("dashboard.mode"), device.get("type", "--").upper()),
        ("IP", ip),
        ("SSID", link.get("SSID") or link_status),
        (tr("dashboard.channel"), device.get("channel", "--")),
        (tr("dashboard.power"), device.get("txpower", "--"))
    ]

    field_width = max(len(name) for name, value in fields)

    hardware_text.set(
        chr(10).join(
            f"{name:<{field_width}} : {value}"
            for name, value in fields
        )
    )

    signal_bar.delete("all")

    raw_signal = link.get("signal", "")

    try:
        signal = float(raw_signal.split()[0])
        signal_text.set(f"{signal:.0f} dBm")

        fraction = max(
            0, min(1, (signal + 100) / 70)
        )

        color = (
            GREEN if signal >= -65
            else ORANGE if signal >= -80
            else "#FF4455"
        )

        signal_label.config(fg=color)

        signal_bar.create_rectangle(
            0, 0,
            signal_bar.winfo_width() * fraction,
            13, fill=color, outline=""
        )

    except (ValueError, IndexError):
        signal_text.set(
            tr("dashboard.no_link") if not connected else "N/A"
        )
        signal_label.config(fg=GRAY)

    rx, tx = traffic[iface]

    rx_text.set(
        f"{rx:.2f} Mbit/s"
        if rx is not None else "-- Mbit/s"
    )

    tx_text.set(
        f"{tx:.2f} Mbit/s"
        if tx is not None else "-- Mbit/s"
    )

    draw_graph(iface)

    status.set(
        tr("dashboard.online", count=len(devices)) +
        f" // {datetime.now():%H:%M:%S}"
    )


def tick():
    try:
        refresh()
    except Exception as error:
        status.set("[" + tr("common.error") + "] " + str(error))

    root.after(1000, tick)


def open_screensaver():

    try:
        from gui.splash_screen import show_splash

        show_splash(root, duration=None)

    except Exception as exc:

        root.deiconify()

        error(
            f"Screensaver initialization failed: {exc}"
        )

        status.set(
            "[" + tr("common.error") + "] "
            + str(exc)
        )


bottom_controls = tk.Frame(root, bg=BG)
bottom_controls.pack(pady=2)

from gui.adaptive_layout import prioritize_footer, compact_text
prioritize_footer(root, bottom_controls)

tk.Button(
    bottom_controls,
    textvariable=lang_var("common.screensaver"),
    command=open_screensaver,
    bg=PANEL,
    fg=CYAN,
    font=("Monospace", 11, "bold"),
    width=22
).pack(side="left", padx=5)

from gui.update_center import open_update_center
tk.Button(bottom_controls, textvariable=lang_var('update.title'), command=lambda: open_update_center(root), bg=PANEL, fg=CYAN, font=('Monospace', 11, 'bold'), width=22).pack(side='left', padx=5)

tk.Button(
    bottom_controls,
    textvariable=lang_var("common.exit"),
    command=root.destroy,
    bg=PANEL,
    fg=ORANGE,
    font=("Monospace", 11, "bold"),
    width=15
).pack(side="left", padx=5)

def event_tick():
    try:
        if adapters:
            observe(list(adapters.values()))
    except Exception:
        error("Event monitoring failed")

    root.after(5000, event_tick)


info("MIXU V3.0 started")
root.after(1500, event_tick)

root.after(200, tick)
def shutdown_kismet():
    from core import kismet_control as kc

    try:
        if kc.process is not None:
            if kc.process.poll() is None:
                info("Shutdown: stopping Kismet")
                kc.stop()
                info("Shutdown: Kismet stopped")

    except Exception as exc:
        error(f"Shutdown: Kismet stop failed: {exc}")


try:
    try:
        from gui.splash_screen import show_splash

        show_splash(root, duration=5000)

    except Exception as exc:
        root.deiconify()
        error(f"Splash initialization failed: {exc}")

    from gui.startup_update import schedule_startup_check
    schedule_startup_check(root)

    root.mainloop()
finally:
    shutdown_kismet()
    info("MIXU V3.0 closed")
