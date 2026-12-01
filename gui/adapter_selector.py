import tkinter as tk
from tkinter import ttk

from core.hardware import discover_adapters
from core.adapter_names import adapter_label


class AdapterSelector(ttk.Combobox):

    def __init__(self, master, **kwargs):

        self.interface_var = kwargs.pop("textvariable")
        self.display_var = tk.StringVar(master=master)

        self.name_map = {}
        self.reverse_map = {}
        self.syncing = False

        super().__init__(
            master,
            textvariable=self.display_var,
            **kwargs
        )

        self.display_var.trace_add(
            "write", self.display_changed
        )

        self.trace_id = self.interface_var.trace_add(
            "write", self.interface_changed
        )

        self.bind(
            "<Destroy>", self.cleanup,
            add="+"
        )

    def cleanup(self, event):

        if event.widget is self:
            try:
                self.interface_var.trace_remove(
                    "write", self.trace_id
                )
            except tk.TclError:
                pass

    def display_changed(self, *_):

        if self.syncing:
            return

        value = self.display_var.get()

        iface = self.reverse_map.get(value)

        if iface is not None:

            self.syncing = True

            try:
                self.interface_var.set(iface)
            finally:
                self.syncing = False

    def interface_changed(self, *_):

        if self.syncing:
            return

        iface = self.interface_var.get()

        self.syncing = True

        try:
            self.display_var.set(
                self.name_map.get(iface, iface)
            )
        finally:
            self.syncing = False

    def __setitem__(self, key, value):

        if key != "values":
            return super().__setitem__(key, value)

        interfaces = list(value)

        if interfaces != list(self.name_map):

            devices = {
                d["interface"]: d
                for d in discover_adapters()
            }

            self.name_map = {
                iface: adapter_label(devices[iface])
                if iface in devices else iface
                for iface in interfaces
            }

            self.reverse_map = {
                name: iface
                for iface, name in self.name_map.items()
            }

        self.syncing = True

        try:
            super().__setitem__(
                key,
                [self.name_map[i] for i in interfaces]
            )
        finally:
            self.syncing = False

        self.interface_changed()
