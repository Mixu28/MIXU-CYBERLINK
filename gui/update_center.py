"""MIXU CYBERLINK - Update Center V1.0."""

import tkinter as tk
import threading
import queue

from tkinter import ttk
from core.update_download import download_and_verify
from core.update_security import TRUSTED_KEY
from core import update_client
from core import update_launch
from tkinter import messagebox
from core.update_handover import verify_staged_update

from core import update_manager
from core.update_settings import (
    load_settings,
    set_automatic_check
)
from core.github_release import (
    fetch_latest_release,
    ReleaseError
)

from core.language import tr
from core.update_manager import update_status, local_changelog
from gui.live_language import LiveLanguage
from gui.language_switch import create_language_switch
from gui.cyber_dialog import show_notice
from gui.adaptive_layout import adaptive_window

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"


def open_update_center(parent):

    win = tk.Toplevel(parent)
    win.configure(bg=BG)

    adaptive_window(win, 780, 620)
    win.minsize(480, 340)

    live = LiveLanguage(win)
    live.title("update.title", prefix="CYBERLINK - ")

    data = update_status()

    available_var = tk.StringVar(
        master=win,
        value=data["available_version"] or "---"
    )

    results = queue.Queue()
    status_key = "update.ready"
    release_data = None
    busy = False

    download_busy = False
    verified_directory = None
    download_results = queue.Queue()
    cancel_event = threading.Event()

    progress_var = tk.IntVar(master=win, value=0)

    flags = create_language_switch(win)
    flags.pack(anchor="e", padx=8, pady=4)

    tk.Label(
        win,
        textvariable=live.variable("update.title"),
        bg=BG,
        fg=CYAN,
        font=("Monospace", 16, "bold")
    ).pack(pady=5)

    # Reserve space for all buttons before content.

    footer = tk.Frame(win, bg=BG)
    footer.pack(
        side="bottom",
        fill="x",
        padx=8,
        pady=6
    )

    def add_button(key, command, row, column, enabled=True):

        button = tk.Button(
            footer,
            textvariable=live.variable(key),
            command=command,
            bg=PANEL,
            fg=CYAN,
            disabledforeground="#64748B",
            activebackground="#20384A",
            activeforeground=CYAN,
            font=("Monospace", 10, "bold"),
            wraplength=180,
            state="normal" if enabled else "disabled"
        )

        button.grid(
            row=row,
            column=column,
            sticky="nsew",
            padx=3,
            pady=3
        )

        return button

    def check_updates():

        nonlocal busy, status_key, release_data
        nonlocal verified_directory

        if busy or download_busy:
            return

        repository = update_manager.REPOSITORY

        if not repository:
            show_notice(
                win,
                "update.title",
                "update.no_repository"
            )
            return

        busy = True
        release_data = None
        verified_directory = None
        status_key = "update.checking"

        available_var.set("---")
        download_button.configure(state="disabled")
        progress_var.set(0)
        check_button.configure(state="disabled")

        render()

        def worker():

            try:
                result = fetch_latest_release(
                    repository,
                    data["installed_version"]
                )

                results.put(("success", result))

            except ReleaseError as error:
                results.put(("error", error.code))

            except Exception:
                results.put(("error", "server_error"))

        threading.Thread(
            target=worker,
            daemon=True
        ).start()

        win.after(100, poll_result)

    def poll_result():

        nonlocal busy, status_key, release_data

        try:
            kind, result = results.get_nowait()

        except queue.Empty:
            win.after(100, poll_result)
            return

        busy = False
        check_button.configure(state="normal")

        if kind == "success":
            release_data = result
            available_var.set(result["version"])
            status_key = "update." + result["status"]

            if (
                result["status"] == "update_available"
                and result.get("tag")
            ):
                download_button.configure(state="normal")

        else:
            status_key = "update." + result

        render()


    def start_download():

        nonlocal download_busy, status_key
        nonlocal verified_directory

        if busy or download_busy or not release_data:
            return

        if release_data["status"] != "update_available":
            return

        if not TRUSTED_KEY.is_file():

            show_notice(
                win,
                "update.title",
                "update.trusted_key_missing"
            )

            return

        download_busy = True
        verified_directory = None
        cancel_event.clear()
        refresh_admin_buttons()

        status_key = "update.downloading"

        progress_var.set(0)
        check_button.configure(state="disabled")
        download_button.configure(state="disabled")
        cancel_button.configure(state="normal")

        render()

        repository = update_manager.REPOSITORY
        tag = release_data["tag"]
        current = data["installed_version"]

        def worker():

            try:

                result = download_and_verify(
                    repository,
                    tag,
                    current,
                    cancel_event,
                    lambda value: download_results.put(
                        ("progress", value)
                    )
                )

                download_results.put(("success", result))

            except Exception:

                kind = (
                    "cancelled"
                    if cancel_event.is_set()
                    else "error"
                )

                download_results.put((kind, None))

        threading.Thread(
            target=worker,
            daemon=True
        ).start()

        win.after(100, poll_download)


    def poll_download():

        nonlocal download_busy, status_key
        nonlocal verified_directory

        while True:

            try:
                kind, result = download_results.get_nowait()

            except queue.Empty:

                win.after(100, poll_download)
                return

            if kind == "progress":

                if result is None:

                    if str(progress_bar["mode"]) != "indeterminate":
                        progress_bar.configure(mode="indeterminate")
                        progress_bar.start(50)

                else:

                    progress_bar.stop()
                    progress_bar.configure(mode="determinate")
                    progress_var.set(result)

                continue

            progress_bar.stop()
            progress_bar.configure(mode="determinate")

            download_busy = False

            check_button.configure(state="normal")
            download_button.configure(state="normal")
            cancel_button.configure(state="disabled")

            if kind == "success" and not cancel_event.is_set():

                verified_directory = result.get(
                    "staged_directory"
                )

                status_key = "update.download_verified"
                progress_var.set(100)
                refresh_admin_buttons()

            elif kind == "cancelled" or cancel_event.is_set():

                status_key = "update.download_cancelled"
                progress_var.set(0)

            else:

                status_key = "update.download_failed"
                progress_var.set(0)

            render()
            return


    def refresh_admin_buttons():

        installation_ready = (
            not busy
            and not download_busy
            and update_client.installation_ready(
                verified_directory
            )
        )

        rollback_ready = (
            not busy
            and not download_busy
            and update_client.rollback_ready()
        )

        install_button.configure(
            state="normal"
            if installation_ready
            else "disabled"
        )

        rollback_button.configure(
            state="normal"
            if rollback_ready
            else "disabled"
        )


    def request_install():

        if not update_client.installation_ready(
            verified_directory
        ):
            return

        if busy or download_busy:
            return

        if not update_client.PRODUCTION_CLIENT_ENABLED:

            show_notice(
                win,
                "update.title",
                "update.admin_pending"
            )

            return

        confirmed = messagebox.askyesno(
            tr("update.title"),
            tr("update.confirm_install"),
            parent=win
        )

        if not confirmed:
            return

        try:

            update_launch.launch(
                "update",
                verified_directory
            )

        except Exception as error:

            messagebox.showerror(
                tr("update.title"),
                str(error),
                parent=win
            )

            return

        win._root().destroy()


    def request_rollback():

        if not update_client.rollback_ready():
            return

        if busy or download_busy:
            return

        if not update_client.PRODUCTION_CLIENT_ENABLED:

            show_notice(
                win,
                "update.title",
                "update.admin_pending"
            )

            return

        confirmed = messagebox.askyesno(
            tr("update.title"),
            tr("update.confirm_rollback"),
            parent=win
        )

        if not confirmed:
            return

        try:

            update_launch.launch("rollback")

        except Exception as error:

            messagebox.showerror(
                tr("update.title"),
                str(error),
                parent=win
            )

            return

        win._root().destroy()


    def close_window():

        cancel_event.set()

        if download_busy:
            return

        progress_bar.stop()
        win.destroy()


    def show_changelog():

        from gui.cyber_dialog import show_message

        show_message(
            lambda: tr("update.changelog"),
            lambda: tr("update.history_text"),
            parent=win
        )

    check_button = add_button(
        "update.check", check_updates, 0, 0
    )
    add_button("update.changelog", show_changelog, 0, 1)
    install_button = add_button(
        "update.install", request_install, 1, 0, False
    )

    rollback_button = add_button(
        "update.rollback", request_rollback, 1, 1, False
    )

    download_button = add_button(
        "update.download",
        start_download,
        2,
        0,
        False
    )

    cancel_button = add_button(
        "update.cancel_download",
        cancel_event.set,
        2,
        1,
        False
    )

    progress_bar = ttk.Progressbar(
        footer,
        variable=progress_var,
        maximum=100,
        mode="determinate"
    )

    progress_bar.grid(
        row=3,
        column=0,
        columnspan=2,
        sticky="ew",
        padx=5,
        pady=4
    )

    close = add_button(
        "common.close",
        close_window,
        4,
        0
    )

    close.grid_configure(columnspan=2)

    for column in range(2):
        footer.columnconfigure(column, weight=1)

    settings_panel = tk.Frame(win, bg=PANEL)

    settings_panel.pack(
        side="bottom",
        fill="x",
        padx=10,
        pady=4
    )

    auto_var = tk.BooleanVar(
        master=win,
        value=load_settings()["automatic_check"]
    )

    def save_auto_setting():

        try:
            set_automatic_check(auto_var.get())

        except OSError:

            auto_var.set(
                load_settings()["automatic_check"]
            )

            show_notice(
                win,
                "update.title",
                "update.settings_error"
            )

    tk.Checkbutton(
        settings_panel,
        textvariable=live.variable("update.auto_check"),
        variable=auto_var,
        command=save_auto_setting,
        bg=PANEL,
        fg=CYAN,
        selectcolor=BG,
        activebackground=PANEL,
        activeforeground=GREEN,
        anchor="w",
        wraplength=420
    ).pack(fill="x", padx=8, pady=3)

    interval_label = tk.Label(
        settings_panel,
        textvariable=live.variable("update.auto_interval"),
        bg=PANEL,
        fg=GREEN,
        wraplength=420,
        justify="left"
    )

    interval_label.pack(fill="x", padx=8, pady=3)

    from gui.adaptive_layout import responsive_wrap
    responsive_wrap(win, interval_label, 40)

    versions = tk.Frame(win, bg=BG)
    versions.pack(fill="x", padx=8, pady=5)

    for key, value, color in (
        (
            "update.installed",
            data["installed_version"],
            GREEN
        ),
        (
            "update.available",
            data["available_version"] or "---",
            CYAN
        )
    ):

        panel = tk.Frame(versions, bg=PANEL)

        panel.pack(
            side="left",
            fill="both",
            expand=True,
            padx=3
        )

        tk.Label(
            panel,
            textvariable=live.variable(key),
            bg=PANEL,
            fg=CYAN,
            font=("Monospace", 9),
            wraplength=190
        ).pack(pady=5)

        tk.Label(
            panel,
            textvariable=(
                available_var
                if key == "update.available"
                else None
            ),
            text=value,
            bg=PANEL,
            fg=color,
            font=("Monospace", 20, "bold")
        ).pack(pady=4)

    frame = tk.Frame(win, bg=PANEL)
    frame.pack(fill="both", expand=True, padx=10, pady=5)

    output = tk.Text(
        frame,
        height=1,
        wrap="word",
        bg=PANEL,
        fg=ORANGE,
        relief="flat",
        font=("Monospace", 10),
        padx=10,
        pady=10
    )

    scroll = tk.Scrollbar(frame, command=output.yview)
    scroll.pack(side="right", fill="y")

    output.configure(yscrollcommand=scroll.set)
    output.pack(side="left", fill="both", expand=True)

    def render():

        output.configure(state="normal")
        output.delete("1.0", "end")

        messages = [
            tr("update.security"),
            tr(status_key)
        ]

        if not update_manager.REPOSITORY:
            messages.append(
                tr("update.no_repository")
            )

        refresh_admin_buttons()

        messages.append(
            tr("update.package_ready")
            if verified_directory
            else tr("update.signature_pending")
        )

        messages.append(
            tr("update.installation_ready")
            if update_client.installation_ready(
                verified_directory
            )
            else tr("update.installation_locked")
        )

        messages.append(
            tr("update.rollback_ready")
            if update_client.rollback_ready()
            else tr("update.rollback_unavailable")
        )

        output.insert(
            "end",
            "\\n\\n".join(messages)
        )

        output.configure(state="disabled")

    live.add(render)
    render()

    win.protocol("WM_DELETE_WINDOW", close_window)
    win.bind("<Escape>", lambda event: close_window())

    def on_destroy(event):

        if event.widget is win:
            cancel_event.set()

    win.bind("<Destroy>", on_destroy, add="+")

    return win
