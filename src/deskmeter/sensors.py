"""Hardware readings: CPU, memory and network (GPU lives in gpu.py).

Everything here degrades gracefully: a reading that is not available on the
current machine is returned as None and the widget simply does not show it.
"""

import os
import platform
import time

import psutil

from . import host


# --------------------------------------------------------------------- CPU

class Cpu:
    # (hwmon chip, preferred labels) in order of preference
    _TEMP_SOURCES = (
        # Tctl drives the fans: on some Ryzen/Threadripper it reads 10 to 27 °C too high
        ("k10temp", ("Tdie", "Tctl")),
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
            for label in labels:
                for e in entries:
                    if e.label == label:
                        return e.current
            return entries[0].current
        return None


# ------------------------------------------------------------------ Memory

def read_memory():
    vm = psutil.virtual_memory()
    return {"used": vm.total - vm.available, "total": vm.total}


# ----------------------------------------------------------------- Network

_VIRTUAL_NICS = ("lo", "veth", "docker", "br-", "virbr", "vnet")
_SYS_NET = "/sys/class/net"


def _is_hardware_nic(name):
    """False for VPNs, bridges, bonds, VLANs...: their traffic also goes through
    a real card, so adding both would count every byte twice."""
    return os.path.exists(f"{_SYS_NET}/{name}/device")


class Net:
    def __init__(self):
        self._last = self._counters()
        self._t = time.monotonic()

    @staticmethod
    def _counters():
        """{interface: (bytes received, bytes sent)}"""
        nics = {name: (s.bytes_recv, s.bytes_sent)
                for name, s in psutil.net_io_counters(pernic=True).items()
                if not name.startswith(_VIRTUAL_NICS)}
        # No card at all (container, WSL): keep what there is
        return {n: v for n, v in nics.items() if _is_hardware_nic(n)} or nics

    def read(self):
        now = time.monotonic()
        cur = self._counters()
        dt = max(now - self._t, 1e-3)
        down = up = 0
        for name, (rx, tx) in cur.items():
            # an interface that has just appeared starts from here, not from zero
            last_rx, last_tx = self._last.get(name, (rx, tx))
            down += max(0, rx - last_rx)
            up += max(0, tx - last_tx)
        self._last, self._t = cur, now
        return {"down": down / dt, "up": up / dt}


# ----------------------------------------------------------------- Cores

def read_cores():
    return psutil.cpu_percent(percpu=True)


# ----------------------------------------------------------------- Disks

_SKIP_FS = {"squashfs", "tmpfs", "devtmpfs", "overlay", "ramfs", "iso9660", "udf",
            "efivarfs", "fuse.portal", "fuse.gvfsd-fuse", "autofs"}
_SKIP_MOUNT_PREFIX = ("/boot/efi", "/efi", "/snap/", "/var/snap/", "/var/lib/docker", "/run/", "/proc", "/sys")
_USER_MOUNTS = "/run/media/"    # USB drives on Fedora, Arch, openSUSE (/media on Debian, Ubuntu)


def _partitions():
    """[(mountpoint, device, fstype)] of the machine, also from inside Flatpak."""
    if host.IN_FLATPAK:
        # findmnt writes a Btrfs subvolume as "/dev/sda2[/@home]"
        return [(m["mount"], m["device"].split("[", 1)[0], m["fstype"]) for m in host.mounts()
                if m["device"].startswith("/dev/")]
    return [(p.mountpoint, p.device, p.fstype) for p in psutil.disk_partitions(all=False)]


def list_mounts():
    """Real, user-visible filesystems: [(mountpoint, device, fstype)]."""
    out, seen = [], set()
    for mp, dev, fs in _partitions():
        if fs in _SKIP_FS:
            continue
        if mp.startswith(_SKIP_MOUNT_PREFIX) and not mp.startswith(_USER_MOUNTS):
            continue
        if dev.startswith("/dev/loop") or dev in seen:
            continue
        seen.add(dev)
        out.append((mp, dev, fs))
    return out


def _usage(mountpoint):
    """(used, total, percent) like psutil.disk_usage; raises OSError if unknown."""
    if host.IN_FLATPAK:
        for m in host.mounts():
            if m["mount"] == mountpoint:
                room = m["used"] + m["avail"]
                pct = round(m["used"] / room * 100, 1) if room else 0.0
                return m["used"], m["total"], pct
        raise OSError(mountpoint)
    u = psutil.disk_usage(mountpoint)
    return u.used, u.total, u.percent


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
                used, total, percent = _usage(mp)
            except OSError:
                continue
            if total < 256 * 1024 ** 2:
                continue  # tiny boot/EFI partitions
            mounts.append({"mount": mp, "device": dev, "used": used, "total": total,
                           "percent": percent})
        now = time.monotonic()
        rd, wr = self._io()
        dt = max(now - self._t, 1e-3)
        io = {"read": max(0.0, (rd - self._last[0]) / dt),
              "write": max(0.0, (wr - self._last[1]) / dt)}
        self._last, self._t = (rd, wr), now
        return {"mounts": mounts, **io}


# --------------------------------------------------------------- Battery

_POWER_SUPPLY = "/sys/class/power_supply"


def _power_supplies():
    """[{attribute: text}] of the computer's own batteries and chargers.

    psutil.sensors_battery() is not used: on a desktop it reports the battery of a
    wireless mouse, it reads only the first of two batteries, and it cannot tell
    whether a laptop is plugged in when charging stops at a limit (80 %...).
    """
    out = []
    try:
        names = sorted(os.listdir(_POWER_SUPPLY))
    except OSError:
        return out
    for name in names:
        s = {}
        for key in ("type", "scope", "present", "online", "status", "capacity",
                    "energy_now", "energy_full", "power_now",
                    "charge_now", "charge_full", "current_now"):
            try:
                with open(f"{_POWER_SUPPLY}/{name}/{key}") as f:
                    s[key] = f.read().strip()
            except (OSError, ValueError):
                pass
        if s.get("scope") != "Device" and s.get("present") != "0":   # Device: mouse, headset...
            out.append(s)
    return out


def _total(batteries, key):
    """Sum over all batteries, None if one of them does not say."""
    try:
        return sum(abs(int(b[key])) for b in batteries)
    except (KeyError, ValueError):
        return None


def read_battery():
    supplies = _power_supplies()
    bats = [s for s in supplies if s.get("type") == "Battery"]
    if not bats:
        return None
    percent = secs = None
    for now_key, full_key, rate_key in (("energy_now", "energy_full", "power_now"),
                                        ("charge_now", "charge_full", "current_now")):
        now, full = _total(bats, now_key), _total(bats, full_key)
        if now is not None and full:
            percent = min(100.0, 100.0 * now / full)
            rate = _total(bats, rate_key)
            if rate:
                secs = int(now / rate * 3600)
            break
    # The kernel's own figure, so that DeskMeter shows the same as the desktop
    capacity = _total(bats, "capacity")
    if capacity is not None and (percent is None or len(bats) == 1):
        percent = min(100.0, capacity / len(bats))
    if percent is None:
        return None

    states = {b.get("status") for b in bats}
    if any(s.get("type") == "Mains" and s.get("online") == "1" for s in supplies):
        plugged = True
    elif "Discharging" in states:
        plugged = False
    else:
        plugged = bool(states & {"Charging", "Full", "Not charging"})

    # Plugged in is not the same as charging: many laptops stop at a limit (BIOS, TLP...)
    if not plugged:
        state = "discharging"
    elif "Charging" in states:
        state = "charging"
    elif states == {"Full"} or percent >= 99.5:
        state = "full"
    elif states & {"Not charging", "Discharging"}:
        state = "not charging"
    else:
        state = "plugged in"        # the battery does not say
    return {"percent": percent, "plugged": plugged, "state": state,
            "secsleft": None if plugged else secs}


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
        # Inside Flatpak only the sandbox's processes are visible: ask the host.
        self._host = host.Processes(self._ncpu) if host.IN_FLATPAK else None

    def read(self, n=5):
        if self._host is not None:
            return self._host.read(n)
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
        with open(host.os_release_path()) as f:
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
