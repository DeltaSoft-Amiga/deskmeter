"""Reading the host system from inside a Flatpak sandbox.

Inside Flatpak, /proc shows only the sandbox's own processes and the mount
table is the sandbox's. For those two readings DeskMeter asks the host
through `flatpak-spawn --host` (the manifest grants org.freedesktop.Flatpak).
Outside Flatpak none of this is used.
"""

import json
import os
import subprocess
import time

IN_FLATPAK = os.path.exists("/.flatpak-info")

_TICKS = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
_PAGE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096


def run(args, timeout=3):
    """Run a command on the host; its stdout, or None when it fails."""
    try:
        # --directory: the sandbox's working directory may not exist on the host.
        r = subprocess.run(["flatpak-spawn", "--host", "--directory=/", *args],
                           capture_output=True,
                           text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 or r.stdout else None


# ----------------------------------------------------------------- Mounts

_mounts_cache = (0.0, [])


def mounts(max_age=5.0):
    """Host filesystems: [{"mount", "device", "fstype", "total", "used", "avail"}]."""
    global _mounts_cache
    t, cached = _mounts_cache
    if time.monotonic() - t < max_age:
        return cached
    out = run(["findmnt", "-J", "-l", "-b", "-o", "TARGET,SOURCE,FSTYPE,SIZE,USED,AVAIL"])
    rows = []
    if out:
        try:
            data = json.loads(out).get("filesystems", [])
        except ValueError:
            data = []
        for f in data:
            try:
                rows.append({"mount": f["target"], "device": f.get("source") or "",
                             "fstype": f.get("fstype") or "",
                             "total": int(f.get("size") or 0), "used": int(f.get("used") or 0),
                             "avail": int(f.get("avail") or 0)})
            except (KeyError, TypeError, ValueError):
                continue
    _mounts_cache = (time.monotonic(), rows)
    return rows


# -------------------------------------------------------------- Processes

class Processes:
    """Top processes of the host, from /proc/<pid>/stat read in one call.

    CPU % is the change in CPU time between two readings, like psutil's
    cpu_percent(): the first reading shows 0 for every process.
    """

    def __init__(self, ncpu):
        self._ncpu = ncpu
        self._last = {}
        self._t = time.monotonic()

    def read(self, n=5):
        out = run(["sh", "-c", "cat /proc/[0-9]*/stat 2>/dev/null"]) or ""
        now = time.monotonic()
        dt = max(now - self._t, 1e-3)
        cur, rows = {}, []
        for line in out.splitlines():
            # pid (comm) state ppid ... ; comm may contain spaces and ')'
            l, r = line.find("("), line.rfind(")")
            if l < 0 or r < 0:
                continue
            try:
                pid = int(line[:l])
                f = line[r + 2:].split()
                cpu_ticks = int(f[11]) + int(f[12])      # utime + stime
                rss = int(f[21]) * _PAGE
            except (ValueError, IndexError):
                continue
            cur[pid] = cpu_ticks
            prev = self._last.get(pid)
            cpu = 0.0
            if prev is not None:
                cpu = (cpu_ticks - prev) / _TICKS / dt * 100.0 / self._ncpu
            rows.append({"name": line[l + 1:r] or "?", "cpu": max(cpu, 0.0), "mem": rss})
        self._last, self._t = cur, now
        by_cpu = sorted(rows, key=lambda x: x["cpu"], reverse=True)[:n]
        by_mem = sorted(rows, key=lambda x: x["mem"], reverse=True)[:n]
        return {"cpu": by_cpu, "mem": by_mem}


# -------------------------------------------------------------- Autostart

def request_autostart(enabled, reason):
    """Ask the Background portal to start DeskMeter at login (or not).

    The portal answers later through a Response signal; DeskMeter does not
    wait for it. Returns False when the portal could not be reached.
    """
    try:
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        options = {
            "reason": GLib.Variant("s", reason),
            "autostart": GLib.Variant("b", bool(enabled)),
            "commandline": GLib.Variant("as", ["deskmeter"]),
            "dbus-activatable": GLib.Variant("b", False),
        }
        bus.call_sync("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                      "org.freedesktop.portal.Background", "RequestBackground",
                      GLib.Variant("(sa{sv})", ("", options)), None,
                      Gio.DBusCallFlags.NONE, 5000, None)
        return True
    except Exception:  # noqa: BLE001 - no portal, no session bus, old GLib
        return False


def os_release_path():
    """The host's os-release (inside Flatpak /etc/os-release is the runtime's)."""
    if IN_FLATPAK and os.path.exists("/run/host/os-release"):
        return "/run/host/os-release"
    return "/etc/os-release"
