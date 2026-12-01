import tkinter as tk
from core.language import tr
from gui.live_language import LiveLanguage
from gui.language_switch import create_language_switch
from tkinter import ttk, filedialog
import threading
import queue
import json
from pathlib import Path

from core.diagnostics import (
    collect_diagnostics,
    format_report
)

from core.event_logger import (
    info, error, read_log,
    log_storage, archive_logs, clear_logs
)

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"
GRAY = "#64748B"
WHITE = "#E2E8F0"


def open_system_center(parent):

    win = tk.Toplevel(parent)
    live = LiveLanguage(win)

    live.title(
        "system.title",
        prefix="MIXU CYBERLINK - "
    )
    win.configure(bg=BG)

    width = min(850, int(win.winfo_screenwidth() * .90))
    height = min(580, int(win.winfo_screenheight() * .85))

    win.geometry(f"{width}x{height}")
    win.minsize(480, 420)

    status = tk.StringVar(value="[" + tr("common.ready") + "]")
    level = tk.StringVar(value="ALL")

    filter_keys = {
        "ALL": "system.all",
        "INFO": "system.info",
        "WARNING": "common.warning",
        "ERROR": "common.error"
    }

    display_level = tk.StringVar(
        value=tr("system.all")
    )

    cached_storage = None
    cached_storage_error = None
    cached_log = ""

    status_renderer = (
        lambda: "[" + tr("common.ready") + "]"
    )

    def set_status(renderer):

        nonlocal status_renderer

        status_renderer = renderer
        status.set(status_renderer())

    report = None
    busy = False
    closed = False
    results = queue.Queue()

    header = tk.Label(
        win,
        bg=BG, fg=CYAN,
        font=("Monospace", 18, "bold")
    )

    header.pack(pady=5)

    live.add(
        lambda: header.configure(
            text="CYBERLINK // " + tr("system.core")
        )
    )

    style = ttk.Style(win)

    style.configure(
        "CyberSystem.TNotebook",
        background=BG,
        bordercolor=PANEL,
        lightcolor=PANEL,
        darkcolor=PANEL,
        borderwidth=0
    )

    style.configure(
        "CyberSystem.TNotebook.Tab",
        background=PANEL,
        foreground=GRAY,
        padding=(12, 6),
        borderwidth=1,
        font=("Monospace", 10, "bold")
    )

    style.map(
        "CyberSystem.TNotebook.Tab",
        background=[
            ("selected", "#193A42"),
            ("active", "#234455")
        ],
        foreground=[
            ("selected", CYAN),
            ("active", CYAN)
        ]
    )

    style.configure(
        "CyberSystem.TCombobox",
        background=PANEL,
        fieldbackground=PANEL,
        foreground=CYAN,
        arrowcolor=CYAN,
        bordercolor="#234455"
    )

    style.map(
        "CyberSystem.TCombobox",
        fieldbackground=[("readonly", PANEL)],
        foreground=[("readonly", CYAN)],
        selectbackground=[("readonly", PANEL)],
        selectforeground=[("readonly", CYAN)]
    )

    tabs = ttk.Notebook(
        win,
        style="CyberSystem.TNotebook"
    )
    tabs.pack(
        fill="both", expand=True,
        padx=8, pady=4
    )

    diagnostic_tab = tk.Frame(tabs, bg=PANEL)
    log_tab = tk.Frame(tabs, bg=PANEL)

    tabs.add(diagnostic_tab, text=tr("system.diagnostics"))
    tabs.add(log_tab, text=tr("system.event_log"))

    live.tab(
        tabs, diagnostic_tab,
        "system.diagnostics"
    )

    live.tab(
        tabs, log_tab,
        "system.event_log"
    )

    def create_text(parent):

        frame = tk.Frame(parent, bg=PANEL)
        frame.pack(fill="both", expand=True)

        text = tk.Text(
            frame,
            bg="#04090F",
            fg=GREEN,
            font=("Monospace", 10),
            wrap="word",
            state="disabled"
        )

        scrollbar = ttk.Scrollbar(
            frame,
            command=text.yview
        )

        text.configure(
            yscrollcommand=scrollbar.set
        )

        scrollbar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)

        text.tag_configure("WARNING", foreground=ORANGE)
        text.tag_configure("ERROR", foreground="#FF4455")

        return text

    diagnostic_output = create_text(diagnostic_tab)

    filters = tk.Frame(log_tab, bg=PANEL)
    filters.pack(fill="x", padx=5, pady=4)

    filter_box = ttk.Combobox(
        filters,
        style="CyberSystem.TCombobox",
        textvariable=display_level,
        values=tuple(
            tr(key) for key in filter_keys.values()
        ),
        state="readonly",
        width=16
    )

    filter_box.pack(side="left")

    def change_level(event=None):

        index = filter_box.current()
        values = tuple(filter_keys)

        if 0 <= index < len(values):
            level.set(values[index])

    filter_box.bind(
        "<<ComboboxSelected>>",
        change_level
    )

    def update_filter_language():

        filter_box.configure(
            values=tuple(
                tr(key)
                for key in filter_keys.values()
            )
        )

        display_level.set(
            tr(filter_keys[level.get()])
        )

    live.add(update_filter_language)

    storage_text = tk.StringVar()
    rotation_text = tk.StringVar()

    storage_panel = tk.Frame(
        log_tab,
        bg=BG,
        highlightbackground="#234455",
        highlightthickness=1
    )

    storage_panel.pack(
        fill="x", padx=5, pady=3
    )

    tk.Label(
        storage_panel,
        textvariable=storage_text,
        bg=BG, fg=CYAN,
        font=("Monospace", 10, "bold")
    ).pack(anchor="w", padx=8, pady=3)

    style.configure(
        "CyberLog.Horizontal.TProgressbar",
        troughcolor="#263746",
        background=GREEN,
        bordercolor=BG,
        lightcolor=GREEN,
        darkcolor=GREEN
    )

    storage_bar = ttk.Progressbar(
        storage_panel,
        style="CyberLog.Horizontal.TProgressbar",
        mode="determinate",
        maximum=100
    )

    storage_bar.pack(
        fill="x", padx=8, pady=2
    )

    tk.Label(
        storage_panel,
        textvariable=rotation_text,
        bg=BG, fg=GREEN,
        font=("Monospace", 8)
    ).pack(anchor="w", padx=8, pady=2)

    log_output = create_text(log_tab)

    def update_storage_text():

        if cached_storage_error is not None:

            storage_text.set(
                tr("common.error") + ": "
                + cached_storage_error
            )

            rotation_text.set("")
            storage_bar["value"] = 0
            return

        if cached_storage is None:
            return

        used = cached_storage["bytes"]
        maximum = cached_storage["max_bytes"]

        storage_text.set(
            tr("log.storage") + ": "
            + f"{used / 1024:.1f} / "
            + f"{maximum / 1024:.0f} KiB"
        )

        storage_bar["value"] = (
            min(100, used * 100 / maximum)
            if maximum else 0
        )

        rotation_text.set(
            tr("log.rotation")
            if cached_storage["rotation"]
            else tr("log.rotation_off")
        )

    def update_storage():

        nonlocal cached_storage
        nonlocal cached_storage_error

        try:
            cached_storage = log_storage()
            cached_storage_error = None

        except Exception as exc:
            cached_storage_error = str(exc)

        update_storage_text()

    def write(widget, content):

        widget.configure(state="normal")
        widget.delete("1.0", "end")

        for line in content.splitlines():

            tag = ""

            if "[ERROR]" in line or "[FAIL]" in line:
                tag = "ERROR"
            elif any(x in line for x in (
                "[WARNING]", "[WARN]", "[MISSING]"
            )):
                tag = "WARNING"

            widget.insert("end", line + "\n", tag)

        widget.configure(state="disabled")

    def refresh_log():

        nonlocal cached_log

        update_storage()

        content = read_log()

        if level.get() != "ALL":
            content = "\n".join(
                line for line in content.splitlines()
                if f"[{level.get()}]" in line
            )

        cached_log = content

        write(
            log_output,
            content or tr("system.no_events")
        )

    def run_diagnostics():

        nonlocal busy

        if busy or closed:
            return

        busy = True
        set_status(
            lambda: "[" + tr("tools.running")
            + "] " + tr("system.running")
        )

        def worker():
            try:
                results.put((
                    collect_diagnostics(), None
                ))
            except Exception as exc:
                results.put((None, str(exc)))

        threading.Thread(
            target=worker,
            daemon=True
        ).start()

        win.after(150, check_result)

    def check_result():

        nonlocal busy, report

        if closed:
            return

        try:
            data, failure = results.get_nowait()

        except queue.Empty:
            win.after(150, check_result)
            return

        busy = False

        if failure:
            error("System diagnostics failed")
            set_status(
                lambda message=failure:
                    "[" + tr("common.error")
                    + "] " + message
            )
            return

        report = data

        write(
            diagnostic_output,
            format_report(report)
        )

        info("System diagnostics completed")

        set_status(
            lambda: "[OK] " + tr("system.completed")
        )

        refresh_log()

    def export_report():

        if report is None:
            set_status(
                lambda: "[" + tr("common.warning")
                + "] " + tr("system.run_first")
            )
            return

        filename = filedialog.asksaveasfilename(
            parent=win,
            title=tr("system.export_title"),
            defaultextension=".txt",
            filetypes=[
                (tr("system.text_report"), "*.txt"),
                (tr("system.json_report"), "*.json")
            ]
        )

        if not filename:
            return

        path = Path(filename)

        try:
            if path.suffix.lower() == ".json":
                content = json.dumps(
                    report,
                    indent=4,
                    ensure_ascii=False
                )
            else:
                content = format_report(report)

            path.write_text(
                content, encoding="utf-8"
            )

            info("Diagnostic report exported")
            set_status(
                lambda: "[OK] " + tr("system.exported")
            )

        except OSError as exc:
            error("Diagnostic export failed")
            set_status(
                lambda message=str(exc):
                    "[" + tr("common.error")
                    + "] " + message
            )

    def archive_event_log():

        try:
            path = archive_logs()

            set_status(
                lambda name=path.name:
                    "[OK] " + tr("log.archived")
                    + ": " + name
            )

            refresh_log()

        except Exception as exc:
            set_status(
                lambda message=str(exc):
                    "[" + tr("common.error")
                    + "] " + message
            )

    def confirm_clear_log():

        dialog = tk.Toplevel(win)

        dialog_live = LiveLanguage(dialog)

        dialog_live.title(
            "log.clear",
            prefix="CYBERLINK - "
        )

        dialog.configure(bg=BG)
        dialog.transient(win)

        dw = min(
            560,
            int(win.winfo_screenwidth() * .85)
        )

        dialog.geometry(f"{dw}x350")

        flags = create_language_switch(
            dialog,
            on_error=lambda message: set_status(
                lambda: "[" + tr("common.error")
                + "] " + message
            )
        )

        flags.pack(anchor="e", padx=8, pady=4)
        dialog.resizable(False, False)

        archive_first = tk.BooleanVar(
            master=dialog, value=True
        )

        tk.Label(
            dialog,
            textvariable=dialog_live.variable(
                "log.confirm"
            ),
            bg=BG, fg=ORANGE,
            font=("Monospace", 13, "bold"),
            wraplength=dw - 30
        ).pack(padx=10, pady=12)

        tk.Label(
            dialog,
            textvariable=dialog_live.variable(
                "log.confirm_body"
            ),
            bg=BG, fg=WHITE,
            font=("Monospace", 10),
            wraplength=dw - 30,
            justify="center"
        ).pack(padx=12, pady=5)

        tk.Checkbutton(
            dialog,
            textvariable=dialog_live.variable(
                "log.archive_first"
            ),
            variable=archive_first,
            bg=BG, fg=GREEN,
            selectcolor=PANEL,
            activebackground=BG,
            activeforeground=GREEN,
            font=("Monospace", 10),
            wraplength=dw - 30
        ).pack(pady=10)

        buttons = tk.Frame(dialog, bg=BG)
        buttons.pack(pady=8)

        def cancel():

            dialog.destroy()

            set_status(
                lambda: "[OK] " + tr("log.cancelled")
            )

        def confirm():

            save_archive = archive_first.get()

            dialog.destroy()

            try:
                path = clear_logs(
                    archive_first=save_archive
                )

                refresh_log()

                set_status(
                    lambda name=path.name if path else "":
                        "[OK] " + tr("log.cleared")
                        + (" | " + name if name else "")
                )

            except Exception as exc:
                set_status(
                    lambda message=str(exc):
                        "[" + tr("common.error")
                        + "] " + message
                )
                refresh_log()

        tk.Button(
            buttons,
            textvariable=dialog_live.variable(
                "log.delete"
            ),
            command=confirm,
            bg=PANEL, fg="#FF4455",
            font=("Monospace", 10, "bold"),
            width=14
        ).pack(side="left", padx=5)

        cancel_btn = tk.Button(
            buttons,
            textvariable=dialog_live.variable(
                "common.cancel"
            ),
            command=cancel,
            bg=PANEL, fg=CYAN,
            font=("Monospace", 10, "bold"),
            width=14
        )

        cancel_btn.pack(side="left", padx=5)

        dialog.protocol(
            "WM_DELETE_WINDOW", cancel
        )

        dialog.bind(
            "<Escape>", lambda event: cancel()
        )

        dialog.grab_set()
        cancel_btn.focus_set()

    def close():

        nonlocal closed

        closed = True
        win.destroy()

    def update_log():

        if closed:
            return

        if tabs.index(tabs.select()) == 1:
            refresh_log()

        win.after(3000, update_log)

    footer = tk.Frame(win, bg=BG)
    footer.pack(
        side="bottom",
        fill="x",
        padx=8,
        pady=4,
        before=tabs
    )

    from gui.adaptive_layout import prioritize_footer, compact_text
    prioritize_footer(win, footer)
    compact_text(win)

    for index, (key, command, color) in enumerate((
        ("system.diagnostics", run_diagnostics, GREEN),
        ("system.export", export_report, CYAN),
        ("system.refresh_log", refresh_log, CYAN),
        ("log.archive", archive_event_log, CYAN),
        ("log.clear", confirm_clear_log, "#FF4455"),
        ("common.close", close, ORANGE)
    )):

        tk.Button(
            footer,
            textvariable=live.variable(key),
            command=command,
            bg=PANEL, fg=color,
            font=("Monospace", 9, "bold")
        ).grid(
            row=index // 3,
            column=index % 3,
            sticky="ew",
            padx=2, pady=2
        )

    for column in range(3):
        footer.columnconfigure(column, weight=1)

    tk.Label(
        win,
        textvariable=status,
        bg=BG, fg=GREEN,
        font=("Monospace", 9),
        wraplength=width - 20
    ).pack(pady=3)

    level.trace_add(
        "write", lambda *_: refresh_log()
    )

    win.protocol("WM_DELETE_WINDOW", close)

    def update_language():

        update_storage_text()
        status.set(status_renderer())

        if not cached_log:

            write(
                log_output,
                tr("system.no_events")
            )

    live.add(update_language)

    refresh_log()
    run_diagnostics()
    update_log()
