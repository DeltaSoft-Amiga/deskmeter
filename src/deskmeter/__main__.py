"""Entry point: `deskmeter` or `python3 -m deskmeter`."""

import os
import signal
import sys


def main():
    if "--version" in sys.argv:
        from . import __version__
        print(f"deskmeter {__version__}")
        return 0
    # Wayland does not let ordinary windows choose or remember their position.
    # Run through XWayland when it is there (GNOME, KDE, ...) so that dragging
    # and position locking work everywhere. Override with GDK_BACKEND=wayland.
    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
        os.environ.setdefault("GDK_BACKEND", "x11")

    # Before GTK starts: the name task managers and window lists show
    from gi.repository import GLib
    GLib.set_prgname("deskmeter")
    GLib.set_application_name("DeskMeter")

    from .app import DeskMeterApp
    app = DeskMeterApp()
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    return app.run(sys.argv[:1])


if __name__ == "__main__":
    sys.exit(main())
