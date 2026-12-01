
"""MIXU CYBERLINK - Unified Control Entry."""

import os
import sys

from .approval_entry import entry as approval_entry
from .adapter_control_candidate import main as adapter_main


def main():

    if os.geteuid() != 0:
        print("[ERROR] Administrator required")
        return 1

    args = sys.argv[1:]

    if len(args) < 2:
        print("[ERROR] Invalid arguments")
        return 1

    iface, action = args[:2]

    try:

        if action in ("approve", "revoke"):

            if len(args) != 2:
                raise ValueError("Invalid arguments")

            result = approval_entry(args)

            print("[OK]", action, iface)
            print("Approved USB models:", sorted(result))

            return 0

        if action in (
            "managed",
            "monitor",
            "frequency",
            "kismet-recovery"
        ):

            expected = 3 if action == "frequency" else 2

            if len(args) != expected:
                raise ValueError("Invalid arguments")

            return adapter_main()

        raise ValueError("Unsupported action")

    except Exception as exc:

        print("[ERROR]", str(exc))
        return 1
