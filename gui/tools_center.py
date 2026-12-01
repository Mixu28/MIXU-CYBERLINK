from gui.adapter_selector import AdapterSelector
import tkinter as tk
from core.language import tr
from gui.live_language import LiveLanguage
from tkinter import ttk
from core.system_tools import find_tool
from core.gateway import get_gateway
import subprocess
import threading
import queue

from core.hardware import discover_adapters
from gui.kismet_center import open_kismet_center

BG = "#080F19"
PANEL = "#101E2B"
CYAN = "#00E5FF"
GREEN = "#00FF99"
ORANGE = "#FFAE35"
GRAY = "#64748B"
WHITE = "#E2E8F0"


def open_tools_center(parent):

    win = tk.Toplevel(parent)
    live = LiveLanguage(win)

    live.title(
        "tools.title",
        prefix="MIXU CYBERLINK - "
    )
    win.configure(bg=BG)

    width = min(850, int(win.winfo_screenwidth() * .90))
    height = min(620, int(win.winfo_screenheight() * .85))

    win.geometry(f"{width}x{height}")
    win.minsize(480, 340)

    status = tk.StringVar(value="[" + tr("common.ready") + "]")
    selected = tk.StringVar()

    results = queue.Queue()
    busy = False
    closed = False
    buttons = []
    availability = {}

    status_renderer = (
        lambda: "[" + tr("common.ready") + "]"
    )

    def set_status(renderer):

        nonlocal status_renderer

        status_renderer = renderer
        status.set(status_renderer())

    def tool_title(key):

        if key in ("WIRESHARK", "NETWORKMANAGER"):
            return key

        return tr(key)

    def button_text(key, available):

        return tool_title(key) + (
            " [" + tr("common.ready") + "]"
            if available
            else " [" + tr("tools.missing") + "]"
        )

    header = tk.Label(
        win,
        bg=BG, fg=CYAN,
        font=("Monospace", 18, "bold")
    )

    header.pack(pady=5)

    live.add(
        lambda: header.configure(
            text="CYBERLINK // " + tr("tools.title")
        )
    )

    selector = AdapterSelector(
        win,
        textvariable=selected,
        state="readonly"
    )
    selector.pack(fill="x", padx=10, pady=4)

    tools = tk.Frame(win, bg=BG)
    tools.pack(fill="x", padx=8)

    output_frame = tk.Frame(win, bg=BG)
    output_frame.pack(
        fill="both", expand=True,
        padx=10, pady=5
    )

    output = tk.Text(
        output_frame,
        bg="#04090F", fg=GREEN,
        insertbackground=GREEN,
        font=("Monospace", 10),
        wrap="word",
        height=8
    )

    scrollbar = ttk.Scrollbar(
        output_frame,
        command=output.yview
    )

    output.configure(
        yscrollcommand=scrollbar.set
    )

    scrollbar.pack(side="right", fill="y")
    output.pack(side="left", fill="both", expand=True)

    def write(text):
        output.delete("1.0", "end")
        output.insert("end", text)
        output.see("1.0")

    def refresh():

        devices = discover_adapters()

        names = [
            d["interface"] for d in devices
        ]

        selector["values"] = names

        if selected.get() not in names:
            selected.set(names[0] if names else "")

        for button, program, title in buttons:

            available = bool(find_tool(program))

            availability[button] = available

            button.configure(
                text=button_text(title, available),
                fg=CYAN if available else GRAY,
                state="normal"
                if available and not busy
                else "disabled"
            )

    def execute(args):

        nonlocal busy

        if busy or closed:
            return

        executable = find_tool(args[0])

        if not executable:
            set_status(
                lambda program=args[0]:
                    "[" + tr("tools.missing") + "] " + program
            )
            return

        busy = True
        set_status(
            lambda program=args[0]:
                "[" + tr("tools.running") + "] " + program
        )

        write("$ " + " ".join(args) + "\n\n")

        refresh()

        def worker():

            try:
                result = subprocess.run(
                    [executable, *args[1:]],
                    capture_output=True,
                    text=True,
                    timeout=20
                )

                text = (
                    result.stdout +
                    result.stderr
                )

                results.put((
                    result.returncode,
                    text or tr("tools.no_output")
                ))

            except Exception as error:
                results.put((1, str(error)))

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
            code, text = results.get_nowait()

        except queue.Empty:
            win.after(150, check_result)
            return

        busy = False

        output.insert("end", text)

        set_status(
            lambda result=code:
                "[OK] " + tr("tools.completed")
                if result == 0
                else "[" + tr("common.error") + "] "
                + tr("tools.exit_code", code=result)
        )

        refresh()

    def launch_wireshark():

        executable = find_tool("wireshark")

        if not executable:
            set_status(
                lambda: "[" + tr("tools.missing")
                + "] Wireshark"
            )
            return

        try:
            subprocess.Popen(
                [executable],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )

            set_status(
                lambda: "[" + tr("tools.started")
                + "] Wireshark"
            )

        except OSError as error:
            set_status(
                lambda message=str(error):
                    "[" + tr("common.error") + "] " + message
            )

    def driver_info():

        iface = selected.get()

        if iface:
            execute(["ethtool", "-i", iface])

    def wlan_info():

        iface = selected.get()

        if iface:
            execute(["/usr/sbin/iw", "dev", iface, "info"])

    def ping_test():

        if busy or closed:
            return

        route = get_gateway()

        if route is None:

            write(tr("tools.no_gateway"))

            set_status(
                lambda: "[" + tr("common.error")
                + "] " + tr("tools.no_gateway")
            )

            return

        execute([
            "ping", "-c", "4", "-W", "2",
            route["gateway"]
        ])

    entries = [
        (
            "WIRESHARK",
            "wireshark",
            launch_wireshark
        ),
        (
            "tools.kismet",
            "kismet",
            lambda: open_kismet_center(win)
        ),
        (
            "tools.route",
            "ip",
            lambda: execute(["ip", "route"])
        ),
        (
            "tools.ping",
            "ping",
            ping_test
        ),
        (
            "tools.usb",
            "lsusb",
            lambda: execute(["lsusb"])
        ),
        (
            "tools.pci",
            "lspci",
            lambda: execute(["lspci", "-nnk"])
        ),
        (
            "tools.rfkill",
            "rfkill",
            lambda: execute(["rfkill", "list"])
        ),
        (
            "tools.wlan",
            "/usr/sbin/iw",
            wlan_info
        ),
        (
            "tools.driver",
            "ethtool",
            driver_info
        ),
        (
            "tools.address",
            "ip",
            lambda: execute(["ip", "-br", "addr"])
        ),
        (
            "NETWORKMANAGER",
            "nmcli",
            lambda: execute(
                ["nmcli", "device", "status"]
            )
        ),
        (
            "tools.system",
            "uname",
            lambda: execute(["uname", "-a"])
        )
    ]

    for i, (title, program, command) in enumerate(entries):

        button = tk.Button(
            tools,
            text=tool_title(title),
            command=command,
            bg=PANEL, fg=CYAN,
            disabledforeground=GRAY,
            font=("Monospace", 9, "bold"),
            padx=4, pady=4
        )

        button.grid(
            row=i // 3,
            column=i % 3,
            sticky="ew",
            padx=2, pady=2
        )

        buttons.append((button, program, title))

    for column in range(3):
        tools.columnconfigure(column, weight=1)

    footer = tk.Frame(win, bg=BG)
    footer.pack(fill="x", padx=10, pady=3)

    from gui.adaptive_layout import prioritize_footer, compact_text
    prioritize_footer(win, footer)
    compact_text(win)

    def copy_output():

        win.clipboard_clear()
        win.clipboard_append(
            output.get("1.0", "end-1c")
        )

        set_status(
            lambda: "[OK] " + tr("tools.copied")
        )

    def close():

        nonlocal closed

        closed = True
        win.destroy()

    for key, command, color in (
        ("common.refresh", refresh, CYAN),
        ("tools.copy", copy_output, CYAN),
        ("tools.clear", lambda: write(""), CYAN),
        ("common.close", close, ORANGE)
    ):

        widget = tk.Button(
            footer,
            text=tr(key),
            command=command,
            bg=PANEL, fg=color,
            font=("Monospace", 9, "bold")
        )

        widget.pack(
            side="left",
            fill="x", expand=True,
            padx=2
        )

        live.text(widget, key)

    tk.Label(
        win,
        textvariable=status,
        bg=BG, fg=GREEN,
        font=("Monospace", 9)
    ).pack(pady=3)

    win.protocol("WM_DELETE_WINDOW", close)

    def welcome_message():

        return (
            tr("tools.diagnostics") + chr(10) * 2
            + "[" + tr("common.ready") + "] "
            + tr("tools.select") + chr(10)
        )

    refresh()

    welcome_text = welcome_message()
    write(welcome_text)

    def update_language():

        nonlocal welcome_text

        for button, program, title in buttons:

            button.configure(
                text=button_text(
                    title,
                    availability.get(button, False)
                )
            )

        current_output = output.get("1.0", "end-1c")

        if current_output == welcome_text:

            welcome_text = welcome_message()
            write(welcome_text)

        status.set(status_renderer())

    live.add(update_language)
