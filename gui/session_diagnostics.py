"""MIXU CYBERLINK - Session Diagnostics GUI."""

import tkinter as tk
from tkinter import ttk

from pathlib import Path

from core.language import tr
from core.kismet_session import classified_inventory
from gui.live_language import LiveLanguage
from gui.language_switch import create_language_switch


BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"


def open_session_diagnostics(parent):

    win = tk.Toplevel(parent)
    win.configure(bg=BG)
    win.transient(parent)

    width = min(780, int(win.winfo_screenwidth() * .90))
    height = min(580, int(win.winfo_screenheight() * .80))

    win.geometry(f"{width}x{height}")
    win.minsize(420, 300)

    live = LiveLanguage(win)

    live.title(
        "session.title",
        prefix="MIXU CYBERLINK - "
    )

    cached = {}
    failed = None
    status_key = "common.ready"

    status = tk.StringVar(master=win)

    flags = create_language_switch(win)

    flags.pack(anchor="e", padx=8, pady=4)

    header = tk.Label(
        win,
        bg=BG,
        fg=CYAN,
        font=("Monospace", 15, "bold")
    )

    header.pack(pady=5)

    tk.Label(
        win,
        textvariable=live.variable("session.readonly"),
        bg=BG,
        fg=ORANGE,
        wraplength=width - 30
    ).pack(pady=4)

    frame = tk.Frame(win, bg=PANEL)

    frame.pack(
        fill="both",
        expand=True,
        padx=10,
        pady=6
    )

    view = tk.Text(
        frame,
        bg="#04090F",
        fg=GREEN,
        font=("Monospace", 10),
        wrap="word",
        state="disabled",
        highlightthickness=0
    )

    scroll = ttk.Scrollbar(
        frame,
        command=view.yview
    )

    view.configure(yscrollcommand=scroll.set)

    scroll.pack(side="right", fill="y")
    view.pack(side="left", fill="both", expand=True)

    view.tag_configure("title", foreground=CYAN)
    view.tag_configure("warning", foreground=ORANGE)

    def render():

        header.configure(
            text="CYBERLINK // " + tr("session.title")
        )

        status.set(tr(status_key))

        position = view.yview()[0]

        view.configure(state="normal")
        view.delete("1.0", "end")

        if failed is not None:

            view.insert(
                "end",
                tr("hardware.failed") + "\n" + failed,
                "warning"
            )

        elif not cached:

            view.insert("end", tr("hardware.empty"))

        else:

            view.insert(
                "end",
                tr("session.report") + "\n\n",
                "title"
            )

            for name, item in sorted(cached.items()):

                classification = item["classification"]

                key = {
                    "auxiliary": "session.auxiliary",
                    "managed_candidate":
                        "session.managed_candidate",
                    "unverified": "session.unverified"
                }.get(classification, "common.unknown")

                tag = (
                    "warning"
                    if classification != "managed_candidate"
                    else "title"
                )

                view.insert("end", name + "\n", "title")

                view.insert(
                    "end",
                    tr(key) + "\n",
                    tag
                )

                view.insert(
                    "end",
                    tr("session.phy") + ": "
                    + Path(item["phy"]).name + "\n"
                )

                view.insert(
                    "end",
                    tr("session.ifindex") + ": "
                    + str(item["ifindex"]) + "\n"
                )

                related = ", ".join(
                    item["related_interfaces"]
                ) or tr("kismet.none")

                view.insert(
                    "end",
                    tr("session.related") + ": "
                    + related + "\n"
                )

                if classification != "managed_candidate":

                    view.insert(
                        "end",
                        tr("session.ownership") + "\n",
                        "warning"
                    )

                view.insert("end", "\n")

        view.configure(state="disabled")
        view.yview_moveto(position)

    def refresh():

        nonlocal cached, failed, status_key

        try:

            cached = classified_inventory()
            failed = None
            status_key = "common.ready"

        except Exception as exc:

            cached = {}
            failed = str(exc)
            status_key = "hardware.failed"

        render()

    def copy_report():

        nonlocal status_key

        win.clipboard_clear()

        win.clipboard_append(
            view.get("1.0", "end-1c")
        )

        status_key = "hardware.copied"
        status.set(tr(status_key))

    footer = tk.Frame(win, bg=BG)

    footer.pack(fill="x", padx=8, pady=6)

    from gui.adaptive_layout import prioritize_footer, compact_text
    prioritize_footer(win, footer)
    compact_text(win)

    for index, (key, command) in enumerate((
        ("common.refresh", refresh),
        ("hardware.copy", copy_report),
        ("common.close", win.destroy)
    )):

        tk.Button(
            footer,
            textvariable=live.variable(key),
            command=command,
            bg=PANEL,
            fg=CYAN,
            font=("Monospace", 10, "bold")
        ).grid(
            row=0,
            column=index,
            sticky="ew",
            padx=3
        )

        footer.columnconfigure(index, weight=1)

    tk.Label(
        win,
        textvariable=status,
        bg=BG,
        fg=GREEN
    ).pack(pady=3)

    live.add(render)

    refresh()
