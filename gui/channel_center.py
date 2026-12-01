from gui.adapter_selector import AdapterSelector
import tkinter as tk
from core.language import tr
from gui.live_language import LiveLanguage
from tkinter import ttk

from core.hardware import discover_adapters
from core.channels import get_channels, get_regulatory

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"
GRAY = "#64748B"
WHITE = "#E2E8F0"


def open_channel_center(parent):

    win = tk.Toplevel(parent)
    live = LiveLanguage(win)

    live.title(
        "channel.title",
        prefix="MIXU CYBERLINK - "
    )
    from gui.adaptive_layout import adaptive_window
    adaptive_window(win, 760, 640)
    win.configure(bg=BG)

    devices = {}

    last_channel = None
    last_regulation = None
    detail_key = "channel.select"
    selected = tk.StringVar()
    band = tk.StringVar(value="2.4 GHz")
    regulation = tk.StringVar()
    details = tk.StringVar(
        value=tr("channel.select")
    )

    header = tk.Label(
        win,
        bg=BG, fg=CYAN,
        font=("Monospace", 22, "bold")
    )

    header.pack(pady=15)

    live.add(
        lambda: header.configure(
            text="CYBERLINK // " + tr("channel.title")
        )
    )

    tk.Label(
        win,
        textvariable=regulation,
        bg=BG, fg=ORANGE,
        font=("Monospace", 11)
    ).pack(pady=5)

    selector = AdapterSelector(
        win,
        textvariable=selected,
        state="readonly",
        font=("Monospace", 12)
    )
    selector.pack(fill="x", padx=20, pady=10)

    bands = tk.Frame(win, bg=BG)
    bands.pack(pady=8)

    channel_grid = tk.Frame(win, bg=BG)
    channel_grid.pack(fill="x", padx=20, pady=10)

    detail_panel = tk.Label(
        win,
        textvariable=details,
        bg=PANEL, fg=WHITE,
        font=("Monospace", 11),
        justify="left",
        anchor="w",
        padx=15, pady=15
    )
    detail_panel.pack(fill="x", padx=20, pady=10)

    def show_details(channel):

        nonlocal last_channel

        last_channel = channel

        state = (
            tr("channel.disabled") if channel["disabled"]
            else "DFS" if channel["dfs"]
            else tr("channel.available")
        )

        power = channel["max_dbm"]
        power = "--" if power is None else str(power)

        details.set(
            f'{tr("dashboard.channel")}: {channel["channel"]}\n'
            f'{tr("channel.frequency")}: {channel["frequency"]} MHz\n'
            f'{tr("channel.band")}: {channel["band"]}\n'
            f'{tr("channel.status")}: {state}\n'
            f'{tr("channel.max_power")}: {power} dBm\n'
            f'NO IR       : {channel["no_ir"]}\n'
            f'{tr("channel.flags")}: {channel["flags"]}'
        )

    def render():

        nonlocal last_channel, detail_key

        last_channel = None
        detail_key = "channel.select"

        for child in channel_grid.winfo_children():
            child.destroy()

        details.set(tr("channel.select"))

        device = devices.get(selected.get())

        if not device:
            return

        channels = get_channels(
            device.get("wiphy", "")
        )

        channels = [
            c for c in channels
            if c["band"] == band.get()
        ]

        if not channels:
            detail_key = "channel.no_channels"
            details.set(tr(detail_key))
            return

        for i in range(7):
            channel_grid.columnconfigure(i, weight=1)

        for i, channel in enumerate(channels):

            if channel["disabled"]:
                color = GRAY
                background = "#19232F"
            elif channel["dfs"] or channel["no_ir"]:
                color = ORANGE
                background = "#493719"
            else:
                color = GREEN
                background = "#10382C"

            tk.Button(
                channel_grid,
                text=str(channel["channel"]),
                bg=background,
                fg=color,
                width=5,
                height=2,
                font=("Monospace", 12, "bold"),
                command=lambda c=channel:
                    show_details(c)
            ).grid(
                row=i // 7,
                column=i % 7,
                sticky="ew",
                padx=3,
                pady=3
            )

    def select_band(value):
        band.set(value)
        render()

    def refresh():

        nonlocal last_regulation

        devices.clear()

        for device in discover_adapters():

            name = device["interface"]

            devices[name] = device

        names = list(devices)
        selector["values"] = names

        if selected.get() not in names:

            external = [
                d["interface"]
                for d in devices.values()
                if d.get("usb")
            ]

            selected.set(
                external[0] if external
                else names[0] if names
                else ""
            )

        last_regulation = get_regulatory()

        update_regulation_text()

        render()

    def update_regulation_text():

        if last_regulation is None:
            return

        reg = last_regulation

        regulation.set(
            f'{tr("channel.region")}: {reg["country"]} | '
            f'{reg["domain"]} | '
            f'{reg.get("description", "")}'
        )

    def update_language():

        update_regulation_text()

        if last_channel is not None:

            show_details(last_channel)

        else:

            details.set(tr(detail_key))

    for value in ("2.4 GHz", "5 GHz", "6 GHz"):

        tk.Button(
            bands,
            text=value,
            bg=PANEL,
            fg=CYAN,
            width=12,
            font=("Monospace", 11, "bold"),
            command=lambda v=value: select_band(v)
        ).pack(side="left", padx=5)

    selector.bind(
        "<<ComboboxSelected>>",
        lambda event: render()
    )

    footer = tk.Frame(win, bg=BG)
    footer.pack(pady=15)

    from gui.adaptive_layout import prioritize_footer, compact_text
    prioritize_footer(win, footer)
    compact_text(win)

    refresh_btn = tk.Button(
        footer,
        bg=PANEL, fg=CYAN,
        width=15,
        command=refresh
    )

    refresh_btn.pack(side="left", padx=8)

    live.text(refresh_btn, "common.refresh")

    close_btn = tk.Button(
        footer,
        bg=PANEL, fg=ORANGE,
        width=15,
        command=win.destroy
    )

    close_btn.pack(side="left", padx=8)

    live.text(close_btn, "common.close")

    live.add(update_language)

    refresh()
