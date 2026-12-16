"""Hardware readings: CPU, memory and network (GPU lives in gpu.py).

Everything here degrades gracefully: a reading that is not available on the
current machine is returned as None and the widget simply does not show it.
"""

import os
import platform
import time

import psutil


# --------------------------------------------------------------------- CPU

class Cpu:
    # (hwmon chip, preferred labels) in order of preference
    _TEMP_SOURCES = (
        ("k10temp", ("Tctl", "Tdie")),
        ("zenpower", ("Tdie", "Tctl")),
        ("coretemp", ("Package id 0",)),
        ("cpu_thermal", ()),
        ("soc_thermal", ()),
        ("acpitz", ()),
    )

    def __init__(self):
        psutil.cpu_percent(None)  # prime the counter

    def read(self):
        return {"percent": psutil.cpu_percent(None), "temp": self._temp()}

    def _temp(self):
        try:
            temps = psutil.sensors_temperatures()
        except (AttributeError, OSError):
            return None
        for chip, labels in self._TEMP_SOURCES:
            entries = temps.get(chip)
            if not entries:
                continue
            for e in entries:
                if not labels or e.label in labels:
                    return e.current
            return entries[0].current
        return None


# ------------------------------------------------------------------ Memory

def read_memory():
    vm = psutil.virtual_memory()
    return {"used": vm.total - vm.available, "total": vm.total}


# ----------------------------------------------------------------- Network

_VIRTUAL_NICS = ("lo", "veth", "docker", "br-", "virbr", "vnet")


class Net:
    def __init__(self):
        self._last = self._counters()
        self._t = time.monotonic()

    @staticmethod
    def _counters():
        rx = tx = 0
        for name, s in psutil.net_io_counters(pernic=True).items():
            if name.startswith(_VIRTUAL_NICS):
                continue
            rx += s.bytes_recv
            tx += s.bytes_sent
        return rx, tx

    def read(self):
        now = time.monotonic()
        rx, tx = self._counters()
        dt = max(now - self._t, 1e-3)
        down = max(0.0, (rx - self._last[0]) / dt)
        up = max(0.0, (tx - self._last[1]) / dt)
        self._last, self._t = (rx, tx), now
        return {"down": down, "up": up}


# ----------------------------------------------------------------- Cores

def read_cores():
    return psutil.cpu_percent(percpu=True)


# ----------------------------------------------------------------- Disks

_SKIP_FS = {"squashfs", "tmpfs", "devtmpfs", "overlay", "ramfs", "iso9660", "udf",
            "efivarfs", "fuse.portal", "fuse.gvfsd-fuse", "autofs"}
_SKIP_MOUNT_PREFIX = ("/boot/efi", "/efi", "/snap/", "/var/snap/", "/var/lib/docker", "/run/", "/proc", "/sys")


def list_mounts():
    """Real, user-visible filesystems: [(mountpoint, device, fstype)]."""
    out, seen = [], set()
    for p in psutil.disk_partitions(all=False):
        if p.fstype in _SKIP_FS or p.mountpoint.startswith(_SKIP_MOUNT_PREFIX):
            continue
        if p.device.startswith("/dev/loop") or p.device in seen:
            continue
        seen.add(p.device)
        out.append((p.mountpoint, p.device, p.fstype))
    return out


def _is_whole_disk(name):
    if name.startswith(("loop", "ram", "zram", "dm-", "md", "sr", "fd")):
        return False
    return os.path.exists(f"/sys/block/{name}")


class Disks:
    def __init__(self):
        self._last = self._io()
        self._t = time.monotonic()

    @staticmethod
    def _io():
        rd = wr = 0
        try:
            counters = psutil.disk_io_counters(perdisk=True) or {}
        except (OSError, RuntimeError):
            counters = {}
        for name, c in counters.items():
            if _is_whole_disk(name):
                rd += c.read_bytes
                wr += c.write_bytes
        return rd, wr

    def read(self, wanted=None):
        mounts = []
        for mp, dev, fs in list_mounts():
            if wanted is not None and mp not in wanted:
                continue
            try:
                u = psutil.disk_usage(mp)
            except OSError:
                continue
            if u.total < 256 * 1024 ** 2:
                continue  # tiny boot/EFI partitions
            mounts.append({"mount": mp, "device": dev, "used": u.used, "total": u.total,
                           "percent": u.percent})
        now = time.monotonic()
        rd, wr = self._io()
        dt = max(now - self._t, 1e-3)
        io = {"read": max(0.0, (rd - self._last[0]) / dt),
              "write": max(0.0, (wr - self._last[1]) / dt)}
        self._last, self._t = (rd, wr), now
        return {"mounts": mounts, **io}


# --------------------------------------------------------------- Battery

def read_battery():
    try:
        b = psutil.sensors_battery()
    except (AttributeError, OSError):
        return None
    if b is None:
        return None
    secs = b.secsleft if isinstance(b.secsleft, int) and b.secsleft >= 0 else None
    return {"percent": b.percent, "plugged": bool(b.power_plugged), "secsleft": secs}


# ------------------------------------------------------------------ Fans

def read_fans():
    try:
        fans = psutil.sensors_fans()
    except (AttributeError, OSError):
        return []
    out = []
    for chip, entries in fans.items():
        for i, e in enumerate(entries):
            out.append({"label": e.label or f"{chip} {i + 1}", "rpm": e.current})
    return out


# ------------------------------------------------------------- Processes

class Processes:
    def __init__(self):
        self._ncpu = psutil.cpu_count() or 1

    def read(self, n=5):
        rows = []
        for p in psutil.process_iter(["name", "cpu_percent", "memory_info"]):
            info = p.info
            mem = info.get("memory_info")
            rows.append({"name": info.get("name") or "?",
                         "cpu": (info.get("cpu_percent") or 0.0) / self._ncpu,
                         "mem": mem.rss if mem else 0})
        by_cpu = sorted(rows, key=lambda r: r["cpu"], reverse=True)[:n]
        by_mem = sorted(rows, key=lambda r: r["mem"], reverse=True)[:n]
        return {"cpu": by_cpu, "mem": by_mem}


# ------------------------------------------------------------ System info

def _os_name():
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.system()


_OS_NAME = None


def read_system():
    global _OS_NAME
    if _OS_NAME is None:
        _OS_NAME = _os_name()
    try:
        load = os.getloadavg()
    except OSError:
        load = None
    return {"host": platform.node(), "os": _OS_NAME, "kernel": platform.release(),
            "uptime": time.time() - psutil.boot_time(), "load": load}
