from gui import cyber_dialog
"""MIXU CYBERLINK - Hardware Manager."""

import tkinter as tk
import threading
import queue
import subprocess
from pathlib import Path
from tkinter import messagebox
from tkinter import ttk
from core.interface_classification import inspect_interface

from core.language import tr
from gui.live_language import LiveLanguage
from core.hardware import discover_adapters
from core.adapter_names import friendly_name
from core.adapter_protection import (
    get_smart_protection, protection_reason
)
from core.hardware_capabilities import inspect_hardware
from core.usb_approval import (
    get_approved_usb, approval_status
)

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"
WHITE = "#E2E8F0"
GRAY = "#64748B"


def open_hardware_manager(parent):

    win = tk.Toplevel(parent)
    win.configure(bg=BG)

    width = min(780, int(win.winfo_screenwidth() * .90))
    height = min(620, int(win.winfo_screenheight() * .85))

    win.geometry(f"{width}x{height}")
    win.minsize(320, 260)

    live = LiveLanguage(win)
    live.title("hardware.title", prefix="MIXU CYBERLINK - ")

    results = queue.Queue()
    approval_results = queue.Queue()
    cached = []
    state = "ready"
    busy = False
    closed = False
    timer = None

    header = tk.Label(
        win, bg=BG, fg=CYAN,
        font=("Monospace", 16, "bold")
    )
    header.pack(pady=8)

    live.add(lambda: header.configure(
        text="CYBERLINK // " + tr("hardware.title")
    ))

    body = tk.Frame(win, bg=BG)
    body.pack_forget()

    output = tk.Text(
        body, bg=PANEL, fg=WHITE,
        insertbackground=CYAN,
        font=("Monospace", 10),
        wrap="word", relief="flat", height=1,
        padx=12, pady=10
    )

    scroll = tk.Scrollbar(body, command=output.yview)
    scroll.pack(side="right", fill="y")

    output.configure(yscrollcommand=scroll.set)
    output.pack(side="left", fill="both", expand=True)

    output.tag_configure("title", foreground=CYAN)
    output.tag_configure("ok", foreground=GREEN)
    output.tag_configure("warning", foreground=ORANGE)

    status = tk.StringVar(master=win)

    selected = tk.StringVar(master=win)
    selectable = []

    def update_status():

        status.set("[ " + tr("hardware." + state) + " ]")

    def render():

        output.configure(state="normal")
        output.delete("1.0", "end")

        if not cached:

            key = "hardware.working" if busy else "hardware.empty"
            output.insert("end", tr(key) + "\n")

        for device, protection, approval, capabilities in cached:

            output.insert(
                "end", friendly_name(device) + "\n",
                "title"
            )

            output.insert(
                "end",
                device["interface"] + "\n"
                + tr("dashboard.driver") + ": "
                + str(device.get("driver") or "--") + "\n"
                + "USB-ID: "
                + str(device.get("usb_id") or "--") + "\n"
            )

            output.insert(
                "end",
                tr("hardware." + protection) + "\n",
                "ok" if protection == "available" else "warning"
            )

            output.insert(
                "end",
                tr("hardware." + approval) + "\n",
                "ok" if approval == "approved" else "warning"
            )

            if device.get("usb"):

                if capabilities is None:

                    output.insert(
                        "end",
                        tr("hardware.unverified") + "\n",
                        "warning"
                    )

                else:

                    output.insert(
                        "end",
                        tr("hardware.modes") + ": "
                        + ", ".join(capabilities["modes"])
                        + "\n"
                        + tr("hardware.bands") + ": "
                        + ", ".join(capabilities["bands"])
                        + "\n"
                    )

                    compatible = capabilities["reported_compatible"]

                    output.insert(
                        "end",
                        tr(
                            "hardware.compatible"
                            if compatible
                            else "hardware.unverified"
                        ) + "\n",
                        "ok" if compatible else "warning"
                    )

            output.insert("end", "\n" + "-" * 38 + "\n\n")

        output.configure(state="disabled")
        update_status()

    def selected_device():

        for device, protection, approval, capabilities in cached:

            label = (
                friendly_name(device)
                + " | " + device["interface"]
                + " | " + str(device.get("usb_id"))
            )

            if label == selected.get():
                return device, protection, approval

        return None


    def helper_ready():

        import stat
        from core.paths import ROOT_HELPER

        engine = Path(
            "/usr/local/lib/mixu-cyberlink/root_engine"
        )

        try:
            launcher_stat = ROOT_HELPER.lstat()
            engine_stat = engine.lstat()

            return (
                stat.S_ISREG(launcher_stat.st_mode)
                and launcher_stat.st_uid == 0
                and not launcher_stat.st_mode & 0o022
                and bool(launcher_stat.st_mode & 0o111)
                and stat.S_ISDIR(engine_stat.st_mode)
                and engine_stat.st_uid == 0
                and not engine_stat.st_mode & 0o022
                and (engine / "dispatch.py").is_file()
            )

        except OSError:
            return False


    def update_approval_buttons(*args):

        approve_btn.configure(state="disabled")
        revoke_btn.configure(state="disabled")

        if busy or closed or not helper_ready():
            return

        if selected.get() not in selectable:
            return

        item = selected_device()

        if item is None:
            return

        device, protection, approval = item

        if protection != "available":
            return

        if approval == "approval_required":
            approve_btn.configure(state="normal")

        elif approval == "approved":
            revoke_btn.configure(state="normal")


    def request_approval(action):

        nonlocal busy, state, timer

        if busy or closed or not helper_ready():
            return

        if selected.get() not in selectable:
            return

        item = selected_device()

        if item is None:
            return

        device, protection, approval = item

        expected = {
            "approve": "approval_required",
            "revoke": "approved"
        }

        if action not in expected:
            return

        if protection != "available":
            return

        if approval != expected[action]:
            return

        key = "hardware." + action

        confirmed = cyber_dialog.askyesno(
            lambda: tr(key),
            lambda: tr(key) + "\\n\\n"
            + friendly_name(device) + "\\n"
            + device["usb_id"] + "\\n\\n"
            + tr("hardware.model_scope"),
            parent=win
        )

        if not confirmed:
            return

        iface = device["interface"]

        busy = True
        state = "working"

        detect_btn.configure(state="disabled")
        inspect_btn.configure(state="disabled")
        selector.configure(state="disabled")

        update_approval_buttons()
        render()

        def run_approval():

            try:

                result = subprocess.run(
                    [
                        "/usr/bin/pkexec",
                        "/usr/local/bin/mixu-cyberlink-control",
                        iface,
                        action
                    ],
                    capture_output=True,
                    text=True,
                    timeout=180
                )

                approval_results.put((
                    result.returncode == 0,
                    result.stdout + result.stderr
                ))

            except Exception as exc:

                approval_results.put((
                    False, str(exc)
                ))

        threading.Thread(
            target=run_approval,
            daemon=True
        ).start()

        timer = win.after(150, poll_approval)


    def poll_approval():

        nonlocal busy, state, timer

        timer = None

        if closed:
            return

        try:
            ok, detail = approval_results.get_nowait()

        except queue.Empty:

            timer = win.after(150, poll_approval)
            return

        busy = False

        if ok:
            cyber_dialog.showinfo(
                lambda: tr("hardware.title"),
                lambda: tr("hardware.approval_updated"),
                parent=win
            )
        else:
            cyber_dialog.showerror(
                lambda: tr("common.error"),
                lambda: tr("hardware.approval_failed")
                + "\\n\\n" + detail[:2000],
                parent=win
            )

        refresh()


    def update_selection():

        previous = selected.get()

        selectable.clear()

        if not busy and state != "failed":

            for device, protection, approval, capabilities in cached:

                if not device.get("usb"):
                    continue

                if protection != "available":
                    continue

                if approval not in (
                    "approved", "approval_required"
                ):
                    continue

                if inspect_interface(
                    device["interface"]
                ) != "managed_candidate":
                    continue

                selectable.append(
                    friendly_name(device)
                    + " | " + device["interface"]
                    + " | " + device["usb_id"]
                )

        selector.configure(
            values=selectable,
            state="readonly" if selectable else "disabled"
        )

        if previous in selectable:
            selected.set(previous)

        elif selectable:
            selector.current(0)

        else:
            selected.set("")

        update_approval_buttons()


    def worker():

        try:

            devices = discover_adapters()
            protected = get_smart_protection()
            approved = get_approved_usb()

            data = []

            for device in devices:

                data.append((
                    device,
                    protection_reason(device, protected),
                    approval_status(device, approved),
                    inspect_hardware(device)
                ))

            results.put((True, data))

        except Exception:

            results.put((False, []))

    def poll():

        nonlocal cached, busy, state, timer

        timer = None

        if closed:
            return

        try:
            ok, data = results.get_nowait()

        except queue.Empty:

            timer = win.after(150, poll)
            return

        cached = data
        busy = False
        state = "ready" if ok else "failed"

        detect_btn.configure(state="normal")
        inspect_btn.configure(state="normal")

        update_selection()
        render()

    def refresh():

        nonlocal busy, state, timer

        if busy or closed:
            return

        busy = True
        state = "working"

        detect_btn.configure(state="disabled")
        inspect_btn.configure(state="disabled")

        update_selection()
        render()

        threading.Thread(
            target=worker, daemon=True
        ).start()

        timer = win.after(150, poll)

    def copy_report():

        nonlocal state

        win.clipboard_clear()
        win.clipboard_append(output.get("1.0", "end-1c"))

        if not busy:
            state = "copied"
            update_status()

    def cleanup(event):

        nonlocal closed, timer

        if event.widget is not win:
            return

        closed = True

        if timer is not None:

            try:
                win.after_cancel(timer)
            except tk.TclError:
                pass

            timer = None

    selection_frame = tk.Frame(win, bg=BG)

    selection_frame.pack(
        fill="x", padx=12, pady=4
    )

    tk.Label(
        selection_frame,
        textvariable=live.variable("hardware.select"),
        bg=BG, fg=CYAN,
        font=("Monospace", 10, "bold")
    ).pack(anchor="w")

    selector = ttk.Combobox(
        selection_frame,
        textvariable=selected,
        state="disabled"
    )

    selector.pack(fill="x", pady=4)

    tk.Label(
        selection_frame,
        textvariable=live.variable("hardware.model_scope"),
        bg=BG, fg=ORANGE,
        wraplength=max(280, width - 40),
        justify="left"
    ).pack(fill="x")

    footer = tk.Frame(win, bg=BG)
    footer.pack(fill="x", padx=10, pady=8)

    footer.columnconfigure(0, weight=1)
    footer.columnconfigure(1, weight=1)

    def button(key, command, row, column, enabled=True):

        widget = tk.Button(
            footer,
            bg=PANEL, fg=CYAN,
            disabledforeground=GRAY,
            wraplength=max(120, width // 2 - 30),
            command=command,
            state="normal" if enabled else "disabled"
        )

        widget.grid(
            row=row, column=column,
            sticky="nsew", padx=3, pady=3
        )

        live.text(widget, key)

        return widget

    detect_btn = button(
        "hardware.detect", refresh, 0, 0
    )

    inspect_btn = button(
        "hardware.inspect", refresh, 0, 1
    )

    approve_btn = button(
        "hardware.approve",
        lambda: request_approval("approve"),
        1, 0, False
    )

    revoke_btn = button(
        "hardware.revoke",
        lambda: request_approval("revoke"),
        1, 1, False
    )

    selector.bind(
        "<<ComboboxSelected>>",
        update_approval_buttons
    )

    button(
        "hardware.copy", copy_report, 2, 0
    )

    button(
        "common.close", win.destroy, 2, 1
    )

    tk.Label(
        win, textvariable=status,
        bg=BG, fg=GREEN,
        font=("Monospace", 9)
    ).pack(pady=(0, 6))

    body.pack(
        fill="both",
        expand=True,
        padx=10,
        pady=4,
        before=selection_frame
    )

    selection_frame.pack_configure(side="bottom")
    footer.pack_configure(side="bottom")

    # Reserve space for controls before expanding content.
    body.pack_forget()
    selection_frame.pack_forget()
    footer.pack_forget()

    footer.pack(side="bottom", fill="x", padx=8, pady=4)

    selection_frame.pack(
        side="bottom", fill="x", padx=10, pady=4
    )

    body.pack(fill="both", expand=True, padx=10, pady=4)

    live.add(render)

    win.bind("<Destroy>", cleanup, add="+")
    win.protocol("WM_DELETE_WINDOW", win.destroy)

    refresh()
