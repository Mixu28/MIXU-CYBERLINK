import tkinter as tk
from core.language import tr
from gui.live_language import LiveLanguage
from gui.language_switch import create_language_switch
from tkinter import ttk
import threading
import queue
import webbrowser
from datetime import datetime

from core import kismet_control as kc
from core.event_logger import info, error

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"
GRAY = "#64748B"


def open_kismet_center(parent):

    win = tk.Toplevel(parent)
    live = LiveLanguage(win)

    live.title(
        "kismet.title",
        prefix="MIXU CYBERLINK - "
    )
    win.configure(bg=BG)

    width = min(780, int(win.winfo_screenwidth() * .90))
    height = min(550, int(win.winfo_screenheight() * .85))

    win.geometry(f"{width}x{height}")
    win.minsize(480, 340)

    server = tk.StringVar(value=tr("kismet.checking"))
    version_text = tk.StringVar(value=tr("kismet.checking"))
    group = tk.StringVar()
    components = tk.StringVar(value=tr("kismet.checking_components"))
    event = tk.StringVar(value="[" + tr("common.ready") + "]")

    results = queue.Queue()

    busy = False
    closed = False
    last_status = None
    timer = None

    cached_state = None
    cached_group = None
    version_failed = False

    event_renderer = (
        lambda: "[" + tr("common.ready") + "]"
    )

    def set_event(renderer):

        nonlocal event_renderer

        event_renderer = renderer
        event.set(event_renderer())

    def translated_variable(binding, renderer):

        variable = tk.StringVar(
            master=binding.owner
        )

        binding.add(
            lambda: variable.set(renderer())
        )

        return variable

    def add_dialog_flags(dialog):

        flags = create_language_switch(
            dialog,
            on_error=lambda message: set_event(
                lambda: "[" + tr("common.error")
                + "] " + message
            )
        )

        flags.pack(
            anchor="e", padx=8, pady=4
        )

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

        widget.pack(pady=3)

        return widget

    header = label(size=18)

    live.add(
        lambda: header.configure(
            text="CYBERLINK // " + tr("kismet.title")
        )
    )
    label(variable=version_text, color=GREEN)
    label(variable=group)
    label(variable=components, color=CYAN, size=9)
    label("WEBUI: 127.0.0.1:2501")

    server_label = label(
        variable=server,
        color=ORANGE,
        size=14
    )

    controls = tk.Frame(win, bg=BG)
    controls.pack(fill="x", padx=8, pady=4)

    log_frame = tk.Frame(win, bg=BG)
    log_frame.pack(
        fill="both", expand=True,
        padx=8, pady=4
    )

    console = tk.Text(
        log_frame,
        bg="#04090F",
        fg=GREEN,
        font=("Monospace", 9),
        wrap="word",
        state="disabled",
        height=8
    )

    scroll = ttk.Scrollbar(
        log_frame,
        command=console.yview
    )

    console.configure(
        yscrollcommand=scroll.set
    )

    scroll.pack(side="right", fill="y")
    console.pack(side="left", fill="both", expand=True)

    def refresh_log():

        content = kc.read_log()

        console.configure(state="normal")
        console.delete("1.0", "end")
        console.insert("end", content)
        console.see("end")
        console.configure(state="disabled")

    def refresh_version():

        nonlocal version_failed

        try:
            version_text.set(kc.version())
            version_failed = False

        except Exception as exc:
            version_failed = True
            version_text.set(tr("kismet.version_failed"))
            set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)

    def execute(action):

        nonlocal busy

        if busy or closed:
            return

        busy = True
        set_event(
            lambda mode=action:
                "[" + tr("tools.running") + "] "
                + tr(
                    "kismet.start"
                    if mode == "start"
                    else "kismet.stop"
                )
        )

        def worker():

            try:

                if action == "start":
                    kc.start()

                elif action == "stop":
                    kc.stop()

                results.put(None)

            except Exception as exc:

                error("Kismet operation failed")
                results.put(str(exc))

        threading.Thread(
            target=worker,
            daemon=True
        ).start()

        win.after(150, check_result)

    def check_result():

        nonlocal busy

        if closed:
            return

        try:
            failure = results.get_nowait()

        except queue.Empty:
            win.after(150, check_result)
            return

        busy = False

        if failure:
            set_event(
                lambda message=failure:
                    "[" + tr("common.error")
                    + "] " + message
            )
        else:
            set_event(lambda: tr("kismet.completed"))

        refresh()

    def open_webui():

        if kc.status() != "RUNNING":
            set_event(lambda: tr("kismet.not_ready"))
            return

        webbrowser.open(kc.WEBUI)

        info("Kismet WebUI opened")

    def display_state(state):

        keys = {
            "RUNNING": "kismet.running",
            "STOPPED": "kismet.stopped",
            "STARTING": "kismet.starting",
            "STOPPING": "kismet.stopping",
            "UNSAFE BIND": "kismet.unsafe"
        }

        return tr(keys[state]) if state in keys else state

    def update_server_text():

        if cached_state is None:

            server.set(tr("kismet.checking"))

        else:

            server.set(
                tr("kismet.server") + ": "
                + display_state(cached_state)
            )

        if cached_group is not None:

            group.set(
                tr("kismet.group_active")
                if cached_group
                else tr("kismet.group_inactive")
            )

        if version_failed:

            version_text.set(
                tr("kismet.version_failed")
            )

    def refresh():

        nonlocal last_status
        nonlocal cached_state, cached_group

        try:

            data = kc.check_components()

            def available(name):
                return (
                    "OK" if data[name]["available"]
                    else "N/A"
                )

            components.set(
                f"WIFI: {available('WIFI')} | "
                f"BT: {available('BT')} | "
                f"SDR: {available('RTL433')}"
            )

            state = kc.status()
            cached_state = state
            cached_group = kc.group_active()

            update_server_text()

            server_label.configure(
                fg=GREEN if state == "RUNNING"
                else ORANGE
            )

            if state != last_status:

                info("Kismet status: " + state)
                last_status = state

            start_btn.configure(
                state="normal"
                if state == "STOPPED" and not busy
                else "disabled"
            )

            stop_btn.configure(
                state="normal"
                if state in ("RUNNING", "STARTING", "UNSAFE BIND")
                and not busy
                else "disabled"
            )

            web_btn.configure(
                state="normal"
                if state == "RUNNING"
                else "disabled"
            )

            if state == "UNSAFE BIND" and not busy:
                error("Kismet unexpected bind address")
                execute("stop")

            refresh_log()

        except Exception as exc:
            set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)

    def manual_status():
        try:
            refresh()
            state = kc.status()
            set_event(
                lambda value=state, stamp=datetime.now():
                    "[OK] " + tr("kismet.server")
                    + ": " + display_state(value)
                    + stamp.strftime(" | %H:%M:%S")
            )
        except Exception as exc:
            set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)

    def manual_version():
        try:
            value = kc.version()
            version_text.set(value)
            set_event(
                lambda version=value, stamp=datetime.now():
                    "[" + tr("kismet.checked") + "] "
                    + version
                    + stamp.strftime(" | %H:%M:%S")
            )
        except Exception as exc:
            set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)

    def manual_components():

        try:
            refresh_version()
            data = kc.check_components()

            available = sum(
                item["available"]
                for item in data.values()
            )

            dialog = tk.Toplevel(win)
            dialog_live = LiveLanguage(dialog)
            dialog_live.title("kismet.component_check", prefix="CYBERLINK - ")
            dialog.configure(bg=BG)
            dialog.transient(win)

            width = min(620, int(win.winfo_screenwidth() * .85))
            height = min(440, int(win.winfo_screenheight() * .75))
            dialog.geometry(f"{width}x{height}")

            tk.Label(
                dialog,
                textvariable=translated_variable(
                    dialog_live,
                    lambda: "CYBERLINK // " + tr("kismet.component_check")
                ),
                bg=BG, fg=CYAN,
                font=("Monospace", 15, "bold")
            ).pack(pady=8)

            tk.Label(
                dialog,
                textvariable=translated_variable(
                    dialog_live,
                    lambda: tr("kismet.available", available=available, total=len(data))
                ),
                bg=BG,
                fg=GREEN if available == len(data) else ORANGE,
                font=("Monospace", 12, "bold")
            ).pack(pady=4)

            frame = tk.Frame(dialog, bg=PANEL)
            frame.pack(fill="both", expand=True, padx=12, pady=4)

            view = tk.Text(
                frame,
                bg=PANEL,
                fg=GREEN,
                font=("Monospace", 11, "bold"),
                wrap="none",
                height=9,
                highlightthickness=0
            )

            scroll = ttk.Scrollbar(
                frame, command=view.yview
            )

            view.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            view.pack(side="left", fill="both", expand=True)

            view.tag_configure("ok", foreground=GREEN)
            view.tag_configure("missing", foreground=ORANGE)

            def update_view():

                position = view.yview()[0]
                view.configure(state="normal")
                view.delete("1.0", "end")

                for name, item in data.items():

                    state = "OK" if item["available"] else tr("tools.missing")
                    tag = "ok" if item["available"] else "missing"

                    view.insert(
                        "end",
                        f"  {name:16} {state:>8}\n",
                        tag
                    )

                view.configure(state="disabled")
                view.yview_moveto(position)

            dialog_live.add(update_view)

            tk.Button(
                dialog,
                textvariable=translated_variable(
                    dialog_live,
                    lambda: tr("common.close")
                ),
                command=dialog.destroy,
                bg=PANEL, fg=ORANGE,
                font=("Monospace", 10, "bold"),
                width=15
            ).pack(side="bottom", fill="x", padx=12, pady=5)
            from gui.adaptive_layout import compact_text
            compact_text(dialog)

            set_event(
                lambda count=available, total=len(data):
                    "[" + tr("kismet.checked") + "] "
                    + tr(
                        "kismet.available",
                        available=count,
                        total=total
                    )
            )

        except Exception as exc:
            set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)

    def quick_start():

        dialog = tk.Toplevel(win)
        dialog_live = LiveLanguage(dialog)
        dialog_live.title("kismet.quick_start", prefix="CYBERLINK - ")
        dialog.configure(bg=BG)
        dialog.transient(win)

        width = min(650, int(win.winfo_screenwidth() * .88))
        height = min(450, int(win.winfo_screenheight() * .80))

        dialog.geometry(f"{width}x{height}")

        tk.Label(
            dialog,
            textvariable=translated_variable(
                dialog_live,
                lambda: "CYBERLINK // " + tr("kismet.quick_start")
            ),
            bg=BG, fg=CYAN,
            font=("Monospace", 15, "bold")
        ).pack(pady=8)

        tk.Label(
            dialog,
            textvariable=translated_variable(
                dialog_live,
                lambda: tr("kismet.guide")
            ),
            bg=BG, fg=GREEN,
            font=("Monospace", 10, "bold")
        ).pack(pady=3)

        frame = tk.Frame(dialog, bg=PANEL)
        frame.pack(fill="both", expand=True, padx=10, pady=5)

        view = tk.Text(
            frame, bg=PANEL, fg=CYAN,
            font=("Monospace", 10),
            wrap="word",
            highlightthickness=0
        )

        scroll = ttk.Scrollbar(frame, command=view.yview)
        view.configure(yscrollcommand=scroll.set)

        scroll.pack(side="right", fill="y")
        view.pack(side="left", fill="both", expand=True)

        def update_view():

            position = view.yview()[0]
            view.configure(state="normal")
            view.delete("1.0", "end")

            steps = [
                (tr("kismet.guide_0"),
                 tr("kismet.guide_1")),
                (tr("kismet.guide_2"),
                 tr("kismet.guide_3")),
                (tr("kismet.guide_4"),
                 tr("kismet.guide_5")),
                (tr("kismet.guide_6"),
                 tr("kismet.guide_7")),
                (tr("kismet.guide_8"),
                 tr("kismet.guide_9"))
            ]

            view.tag_configure("heading", foreground=CYAN,
                               font=("Monospace", 10, "bold"))
            view.tag_configure("body", foreground="#E2E8F0")
            view.tag_configure("warning", foreground=ORANGE)

            for heading, body in steps:
                view.insert("end", heading + chr(10), "heading")
                view.insert("end", body + chr(10) * 2, "body")

            view.insert(
                "end",
                tr("kismet.guide_10")
                + chr(10)
                + tr("kismet.guide_11")
                + chr(10)
                + tr("kismet.guide_12"),
                "warning"
            )

            view.configure(state="disabled")
            view.yview_moveto(position)

        dialog_live.add(update_view)

        tk.Button(
            dialog,
            textvariable=translated_variable(
                dialog_live,
                lambda: tr("common.close")
            ),
            command=dialog.destroy,
            bg=PANEL, fg=ORANGE,
            font=("Monospace", 10, "bold"),
            width=15
        ).pack(side="bottom", fill="x", padx=12, pady=5)
        from gui.adaptive_layout import compact_text
        compact_text(dialog)

    def check_adapter():

        from core.kismet_recovery import discover

        try:
            adapters = discover()

            dialog = tk.Toplevel(win)
            dialog_live = LiveLanguage(dialog)
            dialog_live.title("kismet.adapter_check", prefix="CYBERLINK - ")
            dialog.configure(bg=BG)
            dialog.transient(win)

            width = min(650, int(win.winfo_screenwidth() * .88))
            height = min(420, int(win.winfo_screenheight() * .75))
            dialog.geometry(f"{width}x{height}")

            tk.Label(
                dialog,
                textvariable=translated_variable(
                    dialog_live,
                    lambda: "CYBERLINK // " + tr("kismet.adapter_check")
                ),
                bg=BG, fg=CYAN,
                font=("Monospace", 15, "bold")
            ).pack(pady=10)

            frame = tk.Frame(dialog, bg=PANEL)
            frame.pack(fill="both", expand=True,
                       padx=10, pady=5)

            view = tk.Text(
                frame,
                bg=PANEL, fg=GREEN,
                wrap="word",
                font=("Monospace", 10),
                highlightthickness=0
            )

            scroll = ttk.Scrollbar(frame, command=view.yview)
            view.configure(yscrollcommand=scroll.set)

            scroll.pack(side="right", fill="y")
            view.pack(side="left", fill="both", expand=True)

            view.tag_configure("title", foreground=CYAN)
            view.tag_configure("warning", foreground=ORANGE)

            def update_view():

                position = view.yview()[0]
                view.configure(state="normal")
                view.delete("1.0", "end")

                if not adapters:
                    view.insert(
                        "end",
                        tr("kismet.no_adapter"),
                        "warning"
                    )

                for item in adapters:

                    view.insert(
                        "end",
                        item["name"] + chr(10)
                        + tr("dashboard.interface") + ": " + item["interface"]
                        + chr(10) * 2,
                        "title"
                    )

                    view.insert(
                        "end",
                        tr("dashboard.mode") + ": " + item["mode"].upper()
                        + chr(10)
                    )

                    view.insert(
                        "end",
                        "NETWORK MANAGER: " + item["nm_state"]
                        + chr(10)
                    )

                    virtual = ", ".join(item["virtual"]) or tr("kismet.none")

                    view.insert(
                        "end",
                        tr("kismet.virtual") + virtual
                        + chr(10)
                    )

                    required = item["recovery_required"]

                    view.insert(
                        "end",
                        (tr("kismet.required") if required
                         else tr("kismet.not_required"))
                        + chr(10) * 2,
                        "warning" if required else "title"
                    )

                view.configure(state="disabled")
                view.yview_moveto(position)

            dialog_live.add(update_view)

            tk.Button(
                dialog,
                textvariable=translated_variable(
                    dialog_live,
                    lambda: tr("common.close")
                ),
                command=dialog.destroy,
                bg=PANEL, fg=ORANGE,
                font=("Monospace", 10, "bold"),
                width=15
            ).pack(side="bottom", fill="x", padx=12, pady=5)
            from gui.adaptive_layout import compact_text
            compact_text(dialog)

            required = sum(
                item["recovery_required"]
                for item in adapters
            )

            set_event(
                lambda count=len(adapters), needed=required:
                    "[" + tr("kismet.checked") + "] "
                    + tr(
                        "kismet.adapter_result",
                        count=count,
                        required=needed
                    )
            )

        except Exception as exc:
            set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)

    def restore_adapter():

        from gui.cyber_dialog import show_notice

        show_notice(
            win,
            "kismet.adapter_recovery",
            "kismet.manual_recovery"
        )


    def legacy_restore_adapter():

        from core.kismet_recovery import discover
        import subprocess

        nonlocal busy

        if busy or closed:
            return

        try:
            if kc.status() != "STOPPED":
                set_event(lambda: tr("kismet.stop_first"))
                return

            candidates = [
                item for item in discover()
                if item["eligible"]
            ]

            if not candidates:
                set_event(
                    lambda: "[OK] "
                    + tr("kismet.not_required")
                )
                notice = tk.Toplevel(win)
                notice_live = LiveLanguage(notice)
                notice_live.title("kismet.adapter_recovery", prefix="CYBERLINK - ")
                notice.configure(bg=BG)
                notice.transient(win)
                notice.resizable(False, False)

                width = min(
                    480,
                    int(win.winfo_screenwidth() * .85)
                )

                notice.geometry(f"{width}x330")

                add_dialog_flags(notice)

                tk.Label(
                    notice,
                    textvariable=translated_variable(
                        notice_live,
                        lambda: "CYBERLINK // " + tr("kismet.adapter_recovery")
                    ),
                    bg=BG, fg=CYAN,
                    font=("Monospace", 12, "bold")
                ).pack(pady=14)

                tk.Label(
                    notice,
                    text="[ OK ]",
                    bg=BG, fg=GREEN,
                    font=("Monospace", 24, "bold")
                ).pack(pady=5)

                tk.Label(
                    notice,
                    textvariable=translated_variable(
                        notice_live,
                        lambda: tr("kismet.not_required")
                    ),
                    bg=BG, fg=GREEN,
                    font=("Monospace", 13, "bold")
                ).pack(pady=6)

                tk.Label(
                    notice,
                    textvariable=translated_variable(
                        notice_live,
                        lambda: tr("kismet.no_target")
                    ),
                    bg=BG, fg=CYAN,
                    font=("Monospace", 10),
                    wraplength=width - 30
                ).pack(pady=4)

                tk.Label(
                    notice,
                    textvariable=translated_variable(
                        notice_live,
                        lambda: tr("kismet.no_changes")
                    ),
                    bg=BG, fg=GRAY,
                    font=("Monospace", 9)
                ).pack(pady=3)

                tk.Button(
                    notice,
                    textvariable=translated_variable(
                        notice_live,
                        lambda: tr("common.close")
                    ),
                    command=notice.destroy,
                    bg=PANEL, fg=ORANGE,
                    activebackground=PANEL,
                    activeforeground=ORANGE,
                    font=("Monospace", 10, "bold"),
                    width=15
                ).pack(pady=10)

                notice.bind(
                    "<Escape>",
                    lambda event: notice.destroy()
                )

                notice.grab_set()
                notice.focus_set()
                return

            dialog = tk.Toplevel(win)
            dialog_live = LiveLanguage(dialog)
            dialog_live.title("kismet.adapter_recovery", prefix="CYBERLINK - ")
            dialog.configure(bg=BG)
            dialog.transient(win)
            dialog.grab_set()

            add_dialog_flags(dialog)

            tk.Label(
                dialog,
                textvariable=translated_variable(
                    dialog_live,
                    lambda: "CYBERLINK // " + tr("kismet.adapter_recovery")
                ),
                bg=BG, fg=CYAN,
                font=("Monospace", 14, "bold")
            ).pack(padx=12, pady=12)

            names = [
                item["name"] + " | " + item["interface"]
                for item in candidates
            ]

            selector = ttk.Combobox(
                dialog,
                values=names,
                state="readonly",
                width=42
            )

            selector.pack(padx=12, pady=8)
            selector.current(0)

            def confirm():

                index = selector.current()

                if index < 0:
                    return

                iface = candidates[index]["interface"]

                try:
                    current = [
                        item for item in discover()
                        if item["interface"] == iface
                        and item["eligible"]
                    ]

                    if kc.status() != "STOPPED" or not current:
                        set_event(lambda: tr("kismet.unavailable"))
                        dialog.destroy()
                        return

                except Exception as exc:
                    set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)
                    return

                dialog.destroy()
                launch_recovery(iface)

            def launch_recovery(iface):

                nonlocal busy

                busy = True
                set_event(lambda: tr("kismet.recovering"))

                def worker():

                    try:
                        result = subprocess.run(
                            [
                                "pkexec",
                                "/usr/local/bin/mixu-wifi-v3-control",
                                iface,
                                "kismet-recovery"
                            ],
                            capture_output=True,
                            text=True,
                            timeout=120
                        )

                        if result.returncode != 0:
                            raise RuntimeError(
                                result.stderr.strip()
                                or result.stdout.strip()
                                or tr("kismet.recovery_failed")
                            )

                        current = [
                            item for item in discover()
                            if item["interface"] == iface
                        ]

                        if (
                            len(current) != 1
                            or current[0]["recovery_required"]
                            or not current[0]["nm_state"].startswith("30 ")
                        ):
                            raise RuntimeError(
                                tr("kismet.verify_failed")
                            )

                        info("Kismet adapter restored: " + iface)
                        results.put(None)

                    except Exception as exc:
                        results.put(str(exc))

                threading.Thread(
                    target=worker,
                    daemon=True
                ).start()

                win.after(150, check_result)

            tk.Button(
                dialog,
                textvariable=translated_variable(
                    dialog_live,
                    lambda: tr("kismet.restore")
                ),
                command=confirm,
                bg=PANEL, fg=GREEN,
                font=("Monospace", 10, "bold"),
                width=16
            ).pack(pady=5)

            tk.Button(
                dialog,
                textvariable=translated_variable(
                    dialog_live,
                    lambda: tr("common.cancel")
                ),
                command=dialog.destroy,
                bg=PANEL, fg=ORANGE,
                width=16
            ).pack(pady=8)

        except Exception as exc:
            set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)

    def manual_log():
        try:
            refresh_log()
            set_event(
                lambda stamp=datetime.now():
                    "[OK] " + tr("kismet.log_refreshed")
                    + stamp.strftime(" | %H:%M:%S")
            )
        except Exception as exc:
            set_event(lambda message=str(exc): "[" + tr("common.error") + "] " + message)

    def auto_refresh():

        nonlocal timer

        if closed:
            return

        if not busy:
            refresh()

        timer = win.after(2000, auto_refresh)

    def button(key, command, color, index):

        widget = tk.Button(
            controls,
            textvariable=live.variable(key),
            command=command,
            bg=PANEL,
            fg=color,
            font=("Monospace", 10, "bold"),
            padx=4, pady=5
        )

        widget.grid(
            row=index // 3,
            column=index % 3,
            sticky="ew",
            padx=3, pady=3
        )

        return widget

    start_btn = button(
        "kismet.start",
        lambda: execute("start"),
        GREEN, 0
    )

    stop_btn = button(
        "kismet.stop",
        lambda: execute("stop"),
        ORANGE, 1
    )

    web_btn = button(
        "kismet.webui",
        open_webui,
        CYAN, 2
    )

    button(
        "kismet.server_status",
        manual_status,
        CYAN, 3
    )

    button(
        "kismet.components",
        manual_components,
        CYAN, 4
    )

    button(
        "kismet.refresh_log",
        manual_log,
        CYAN, 5
    )

    button(
        "kismet.quick_start",
        quick_start,
        CYAN, 6
    )

    button(
        "kismet.check_adapter",
        check_adapter,
        CYAN, 7
    )

    button(
        "kismet.restore_adapter",
        restore_adapter,
        GREEN, 8
    )

    from gui.session_diagnostics import (
        open_session_diagnostics
    )

    session_btn = button(
        "session.title",
        lambda: open_session_diagnostics(win),
        CYAN, 9
    )

    session_btn.grid(
        row=3,
        column=0,
        columnspan=3,
        sticky="ew",
        padx=3,
        pady=3
    )

    for column in range(3):
        controls.columnconfigure(column, weight=1)

    def close():

        nonlocal closed

        if busy:
            return

        closed = True

        if timer is not None:
            win.after_cancel(timer)

        win.destroy()

    label(variable=event, color=GREEN, size=9)

    close_button = tk.Button(
        win,
        textvariable=live.variable("common.close"),
        command=close,
        bg=PANEL,
        fg=ORANGE
    )
    close_button.pack(side="bottom", fill="x", padx=10, pady=4)
    from gui.adaptive_layout import prioritize_footer, compact_text
    prioritize_footer(win, close_button)
    compact_text(win)

    win.protocol("WM_DELETE_WINDOW", close)

    def update_language():

        update_server_text()

        event.set(event_renderer())

    live.add(update_language)

    refresh_version()
    auto_refresh()
