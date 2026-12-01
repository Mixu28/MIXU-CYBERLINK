from gui.adapter_selector import AdapterSelector
import tkinter as tk
from core.language import tr
from gui.live_language import LiveLanguage
from tkinter import ttk
from datetime import datetime
from modules.dual_scanner import read_networks
import threading
import subprocess
import queue

from core.hardware import discover_adapters
from modules.wifi_scanner import (
    get_networks,
    channel_distribution
)

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"
GRAY = "#64748B"
WHITE = "#E2E8F0"


def open_scanner_center(parent):

    win = tk.Toplevel(parent)
    live = LiveLanguage(win)

    live.title(
        "scanner.title",
        prefix="MIXU CYBERLINK - "
    )
    win.configure(bg=BG)

    width = min(900, int(win.winfo_screenwidth() * .92))
    height = min(600, int(win.winfo_screenheight() * .85))

    win.geometry(f"{width}x{height}")
    win.minsize(480, 320)

    selected = tk.StringVar()
    band = tk.StringVar(value="ALL")
    source = tk.StringVar(value="COMBINED")
    status = tk.StringVar(value="[" + tr("common.ready") + "]")
    summary = tk.StringVar(value=tr("scanner.no_data"))

    band_display = tk.StringVar(master=win)
    source_display = tk.StringVar(master=win)

    band_values = (
        "ALL", "2.4 GHz", "5 GHz", "6 GHz"
    )

    source_values = (
        "COMBINED", "AUTO", "KERNEL", "NM CACHE"
    )

    source_keys = {
        "ALL": "scanner.filter_all",
        "COMBINED": "scanner.filter_combined",
        "AUTO": "scanner.filter_auto",
        "KERNEL": "scanner.filter_kernel",
        "NM CACHE": "scanner.filter_nm",
        "KERNEL CACHE": "scanner.filter_kernel_cache"
    }

    def source_name(value):

        key = source_keys.get(value)

        return tr(key) if key else value

    status_renderer = (
        lambda: "[" + tr("common.ready") + "]"
    )

    def set_status(renderer):

        nonlocal status_renderer

        status_renderer = renderer
        status.set(status_renderer())

    row_networks = {}
    has_rendered = False

    running = False
    busy = False
    closed = False
    generation = 0

    networks = []
    devices = {}
    results = queue.Queue()

    sort_key = "rssi"
    reverse = True

    def label(text="", variable=None,
              color=CYAN, size=10):

        widget = tk.Label(
            win,
            text=text,
            textvariable=variable,
            bg=BG,
            fg=color,
            font=("Monospace", size, "bold")
        )

        widget.pack(pady=2)
        return widget

    header = label(size=18)

    live.add(
        lambda: header.configure(
            text="CYBERLINK // " + tr("scanner.title")
        )
    )

    subtitle = label(color=GRAY)
    live.text(subtitle, "scanner.subtitle")

    toolbar = tk.Frame(win, bg=BG)
    toolbar.pack(fill="x", padx=8, pady=3)

    selector = AdapterSelector(
        toolbar,
        textvariable=selected,
        state="readonly",
        width=25
    )
    selector.pack(side="left", fill="x", expand=True)

    band_selector = ttk.Combobox(
        toolbar,
        textvariable=band_display,
        values=tuple(source_name(v) for v in band_values),
        state="readonly",
        width=10
    )
    band_selector.pack(side="right", padx=5)

    source_selector = ttk.Combobox(
        toolbar,
        textvariable=source_display,
        values=tuple(source_name(v) for v in source_values),
        state="readonly",
        width=10
    )
    source_selector.pack(side="right", padx=5)

    label(variable=summary, color=GREEN)

    style = ttk.Style(win)

    style.configure(
        "Mixu.Treeview",
        background=PANEL,
        fieldbackground=PANEL,
        foreground=WHITE,
        rowheight=23,
        font=("Monospace", 9)
    )

    style.configure(
        "Mixu.Treeview.Heading",
        font=("Monospace", 9, "bold")
    )

    table_frame = tk.Frame(win, bg=BG)
    table_frame.pack(
        fill="both", expand=True,
        padx=8, pady=3
    )

    columns = (
        "ssid", "band", "channel",
        "frequency", "signal", "rssi", "age_ms", "security", "source"
    )

    tree = ttk.Treeview(
        table_frame,
        columns=columns,
        show="headings",
        style="Mixu.Treeview"
    )

    scrollbar = ttk.Scrollbar(
        table_frame,
        orient="vertical",
        command=tree.yview
    )

    tree.configure(yscrollcommand=scrollbar.set)

    scrollbar.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)

    headings = {
        "ssid": ("SSID", 170),
        "band": (tr("scanner.band"), 70),
        "channel": (tr("scanner.channel"), 40),
        "frequency": ("MHz", 65),
        "signal": (tr("scanner.signal"), 70),
        "rssi": ("RSSI dBm", 75),
        "age_ms": (tr("scanner.age"), 70),
        "security": (tr("scanner.security"), 100),
        "source": (tr("scanner.source"), 100)
    }

    def sort_by(key):
        nonlocal sort_key, reverse

        if sort_key == key:
            reverse = not reverse
        else:
            sort_key = key
            reverse = key in ("signal", "rssi")

        render()

    for key, (title, size) in headings.items():

        tree.heading(
            key,
            text=title,
            command=lambda k=key: sort_by(k)
        )

        tree.column(
            key, width=size,
            minwidth=30,
            stretch=True
        )

    for column, key in {
        "band": "scanner.band",
        "channel": "scanner.channel",
        "signal": "scanner.signal",
        "age_ms": "scanner.age",
        "security": "scanner.security",
        "source": "scanner.source"
    }.items():

        live.heading(tree, column, key)

    tree.tag_configure("strong", foreground=GREEN)
    tree.tag_configure("medium", foreground=CYAN)
    tree.tag_configure("weak", foreground=ORANGE)

    graph = tk.Canvas(
        win,
        bg=PANEL,
        height=85,
        highlightthickness=0
    )

    graph.pack(fill="x", padx=8, pady=4)

    def draw_channels():

        graph.delete("all")

        selected_band = band.get()

        if selected_band == "ALL":
            selected_band = "2.4 GHz"

        counts = channel_distribution(
            networks, selected_band
        )

        if selected_band == "2.4 GHz":
            channels = list(range(1, 15))
        else:
            channels = sorted(counts)

        w = max(graph.winfo_width(), 100)
        h = max(graph.winfo_height(), 70)

        graph.create_text(
            8, 8,
            text=tr("scanner.distribution") + " // " + selected_band,
            anchor="nw",
            fill=CYAN,
            font=("Monospace", 9, "bold")
        )

        if not channels:
            return

        peak = max([1] + list(counts.values()))
        step = (w - 20) / len(channels)

        for i, channel in enumerate(channels):

            count = counts.get(channel, 0)
            x = 10 + i * step
            bar_height = (h - 42) * count / peak

            graph.create_rectangle(
                x + 3,
                h - 17 - bar_height,
                x + step - 3,
                h - 17,
                fill=CYAN,
                outline=""
            )

            graph.create_text(
                x + step / 2,
                h - 8,
                text=str(channel),
                fill=GRAY,
                font=("Monospace", 8)
            )

            if count:
                graph.create_text(
                    x + step / 2,
                    h - 24 - bar_height,
                    text=str(count),
                    fill=WHITE,
                    font=("Monospace", 8)
                )

    def render():

        nonlocal has_rendered

        has_rendered = True

        tree.delete(*tree.get_children())
        row_networks.clear()

        visible = [
            n for n in networks
            if band.get() == "ALL"
            or n["band"] == band.get()
        ]

        known = [
            n for n in visible
            if n.get(sort_key) is not None
        ]
        unknown = [
            n for n in visible
            if n.get(sort_key) is None
        ]

        visible = sorted(
            known,
            key=lambda n: n[sort_key],
            reverse=reverse
        ) + unknown

        for n in visible:

            signal = n.get("signal")
            rssi = n.get("rssi")
            age = n.get("age_ms")

            if rssi is not None:
                tag = (
                    "strong" if rssi >= -55
                    else "medium" if rssi >= -75
                    else "weak"
                )
            elif signal is not None:
                tag = (
                    "strong" if signal >= 70
                    else "medium" if signal >= 40
                    else "weak"
                )
            else:
                tag = ""

            row_id = tree.insert(
                "", "end",
                values=(
                    n["ssid"],
                    n["band"],
                    n["channel"],
                    n["frequency"],
                    signal if signal is not None else tr("scanner.na"),
                    f"{rssi:.1f}" if rssi is not None else tr("scanner.na"),
                    age if age is not None else tr("scanner.na"),
                    n["security"],
                    source_name(
                        n.get("source", "N/A")
                    )
                ),
                tags=(tag,)
            )

            row_networks[row_id] = n

        update_summary()
        draw_channels()

    def update_summary():

        if not has_rendered:
            summary.set(tr("scanner.no_data"))
            return

        count24 = sum(
            n["band"] == "2.4 GHz"
            for n in networks
        )

        count5 = sum(
            n["band"] == "5 GHz"
            for n in networks
        )

        count6 = sum(
            n["band"] == "6 GHz"
            for n in networks
        )

        summary.set(
            f"{tr('scanner.total')}: {len(networks)}  |  "
            f"2.4G: {count24}  |  "
            f"5G: {count5}  |  "
            f"6G: {count6}"
        )

    def refresh_devices():

        devices.clear()

        for device in discover_adapters():

            if (
                device.get("usb")
                and device.get("type") == "managed"
                and not device.get("protected")
            ):
                devices[device["interface"]] = device

        names = list(devices)
        selector["values"] = names

        if selected.get() not in names:
            selected.set(names[0] if names else "")

    def detect_usb():

        previous = selected.get()

        try:
            refresh_devices()
        except Exception as error:
            set_status(
                lambda message=str(error):
                    "[" + tr("common.error") + "] " + message
            )
            return

        count = len(devices)

        if previous != selected.get():
            change_adapter()

        if not count:
            set_status(
                lambda: "[" + tr("common.warning") + "] "
                + tr("scanner.no_adapter")
            )
            return

        set_status(
            lambda amount=count, stamp=datetime.now():
                "[OK] " + tr(
                    "scanner.detected", count=amount
                ) + stamp.strftime(" // %H:%M:%S")
        )

    def refresh(rescan=False):

        nonlocal busy

        if closed or busy:
            return

        iface = selected.get()

        if not iface:
            set_status(
                lambda: "[" + tr("common.error") + "] "
                + tr("scanner.no_adapter")
            )
            return

        busy = True
        token = generation

        requested_source = source.get()
        set_status(
            lambda scanning=rescan, mode=requested_source:
                tr("scanner.running")
                if scanning else
                "[" + tr("scanner.reading") + "] "
                + source_name(mode)
        )

        def worker():
            try:
                if rescan:

                    current = next(
                        (
                            d for d in discover_adapters()
                            if d["interface"] == iface
                        ),
                        None
                    )

                    if (
                        not current
                        or not current.get("usb")
                        or current.get("protected")
                        or current.get("type") != "managed"
                    ):
                        raise RuntimeError(
                            tr("scanner.error_managed")
                        )

                    link = subprocess.run(
                        ["/usr/sbin/iw", "dev", iface, "link"],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )

                    if (
                        link.returncode != 0
                        or link.stdout.strip() != "Not connected."
                    ):
                        raise RuntimeError(
                            tr("scanner.error_disconnect")
                        )

                    scan = subprocess.run(
                        [
                            "/bin/nmcli",
                            "--wait", "20",
                            "device", "wifi", "list",
                            "ifname", iface,
                            "--rescan", "yes"
                        ],
                        capture_output=True,
                        text=True,
                        timeout=25
                    )

                    if scan.returncode != 0:
                        raise RuntimeError(
                            scan.stderr.strip()
                            or tr("scanner.error_rescan")
                        )

                data, actual, warning = read_networks(
                    iface, requested_source
                )
                results.put(
                    (token, data, None, actual, warning)
                )
            except Exception as error:
                results.put(
                    (token, [], str(error), "", "")
                )

        threading.Thread(
            target=worker,
            daemon=True
        ).start()

        win.after(150, check_result)

    def check_result():

        nonlocal busy, networks

        if closed:
            return

        try:
            token, data, error, actual, warning = results.get_nowait()
        except queue.Empty:
            win.after(150, check_result)
            return

        busy = False

        if token != generation:
            refresh()
            return

        if error:
            set_status(
                lambda message=error:
                    "[" + tr("common.error") + "] " + message
            )
            return

        networks = data

        render()

        set_status(
            lambda mode=actual, count=len(networks),
                   stamp=datetime.now(), fallback=bool(warning):
                "[OK] " + source_name(mode)
                + f" // {count} AP // "
                + stamp.strftime("%H:%M:%S")
                + (" // " + tr("scanner.fallback")
                   if fallback else "")
        )

    def auto_update():

        if closed:
            return

        if running:
            refresh()
            win.after(5000, auto_update)

    def start():

        nonlocal running

        if running:
            return

        running = True
        auto_update()

    def stop():

        nonlocal running

        running = False
        set_status(
            lambda: "[" + tr("scanner.stopped") + "]"
        )

    def change_adapter(event=None):

        nonlocal generation, networks, sort_key, reverse

        generation += 1
        networks = []

        sort_key = (
            "signal" if source.get() == "NM CACHE"
            else "rssi"
        )
        reverse = True

        render()
        set_status(
            lambda: "[" + tr("common.ready") + "] "
            + tr("scanner.changed")
        )
        refresh()

    def close():

        nonlocal closed, running

        closed = True
        running = False
        win.destroy()

    selector.bind(
        "<<ComboboxSelected>>",
        change_adapter
    )

    def select_source(event=None):

        index = source_selector.current()

        if 0 <= index < len(source_values):

            value = source_values[index]

            if value != source.get():
                source.set(value)
                change_adapter()

    def select_band(event=None):

        index = band_selector.current()

        if 0 <= index < len(band_values):

            band.set(band_values[index])
            render()

    source_selector.bind(
        "<<ComboboxSelected>>",
        select_source
    )

    band_selector.bind(
        "<<ComboboxSelected>>",
        select_band
    )

    graph.bind(
        "<Configure>",
        lambda event: draw_channels()
    )

    footer = tk.Frame(win, bg=BG)
    footer.pack(fill="x", padx=8, pady=3)

    from gui.adaptive_layout import prioritize_footer, compact_text
    prioritize_footer(win, footer)
    compact_text(win)

    for index, (key, command, color) in enumerate((
        ("common.start", start, GREEN),
        ("common.stop", stop, ORANGE),
        ("scanner.refresh", refresh, CYAN),
        ("scanner.rescan", lambda: refresh(True), GREEN),
        ("scanner.detect", detect_usb, CYAN),
        ("common.close", close, ORANGE)
    )):

        widget = tk.Button(
            footer,
            text=tr(key),
            command=command,
            bg=PANEL,
            fg=color,
            font=("Monospace", 9, "bold")
        )

        widget.grid(
            row=index // 3,
            column=index % 3,
            sticky="ew",
            padx=2,
            pady=2
        )

        live.text(widget, key)

    for column in range(3):
        footer.columnconfigure(column, weight=1)

    label(variable=status, color=GREEN, size=9)

    win.protocol("WM_DELETE_WINDOW", close)

    def update_language():

        band_selector.configure(
            values=tuple(
                source_name(v) for v in band_values
            )
        )

        source_selector.configure(
            values=tuple(
                source_name(v) for v in source_values
            )
        )

        band_display.set(source_name(band.get()))
        source_display.set(source_name(source.get()))

        for row_id, network in row_networks.items():

            if not tree.exists(row_id):
                continue

            for column, field in (
                ("signal", "signal"),
                ("rssi", "rssi"),
                ("age_ms", "age_ms")
            ):

                if network.get(field) is None:
                    tree.set(
                        row_id, column, tr("scanner.na")
                    )

            tree.set(
                row_id,
                "source",
                source_name(
                    network.get("source", "N/A")
                )
            )

        update_summary()
        draw_channels()
        status.set(status_renderer())

    live.add(update_language)

    refresh_devices()
    refresh()
