"""MIXU CYBERLINK - Startup Update Service."""

import queue
import threading

from core import update_manager
from core import update_settings
from core.github_release import fetch_latest_release
from core.language import tr
from gui.cyber_dialog import show_message


def schedule_startup_check(root):

    def start():

        repository = update_manager.REPOSITORY

        if not repository:
            return

        if not update_settings.automatic_check_due():
            return

        try:
            current = update_manager.installed_version()

            # Record the attempt before accessing GitHub.
            update_settings.record_check()

        except (OSError, ValueError):
            return

        results = queue.Queue()

        def worker():

            try:
                result = fetch_latest_release(
                    repository,
                    current
                )

                results.put(result)

            except Exception:
                results.put(None)

        def poll():

            try:
                result = results.get_nowait()

            except queue.Empty:
                root.after(200, poll)
                return

            if not result:
                return

            if not update_settings.load_settings()[
                "automatic_check"
            ]:
                return

            if result["status"] != "update_available":
                return

            show_message(
                lambda: tr("update.title"),
                lambda: (
                    tr("update.update_available")
                    + "\n\n"
                    + tr("update.installed")
                    + ": " + current
                    + "\n"
                    + tr("update.available")
                    + ": " + result["version"]
                    + "\n\n"
                    + tr("update.installation_locked")
                ),
                parent=root
            )

        threading.Thread(
            target=worker,
            daemon=True
        ).start()

        root.after(200, poll)

    root.after(7000, start)
