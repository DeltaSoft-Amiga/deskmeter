"""GPU readings for NVIDIA, AMD and Intel.

- NVIDIA: the proprietary driver's NVML library (libnvidia-ml.so.1), via ctypes.
- AMD (amdgpu): /sys/class/drm/cardN/device.
- Intel (i915 and xe): frequency and temperature from sysfs. Usage comes from
  the i915 PMU through perf_event_open, which the kernel allows only when
  kernel.perf_event_paranoid <= 0 or the process has CAP_PERFMON.

Every GPU object has: id (stable across reboots), name, vendor, read().
read() returns percent, temp, freq, vram_used and vram_total; any of them
may be None.
"""

import ctypes
import errno
import glob
import os
import platform
import struct
import subprocess
import time


def _read(path, cast=str):
    if not path:
        return None
    try:
        with open(path) as f:
            return cast(f.read().strip())
    except (OSError, ValueError):
        return None


def _first(paths, cast=int):
    for p in paths:
        v = _read(p, cast)
        if v is not None:
            return v
    return None


def _lspci_name(slot):
    """Marketing name of a PCI device, e.g. 'Radeon RX 6700 XT'."""
    try:
        out = subprocess.run(["lspci", "-mm", "-s", slot], capture_output=True,
                             text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    parts = out.split('"')
    if len(parts) < 6:
        return None
    device = parts[5]
    if "[" in device and "]" in device:
        device = device[device.index("[") + 1:device.rindex("]")]
    return device.strip() or None


# ------------------------------------------------------------------ NVIDIA

class _NvUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvMemory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong),
                ("free", ctypes.c_ulonglong),
                ("used", ctypes.c_ulonglong)]


_nvml = None


def _load_nvml():
    global _nvml
    if _nvml is None:
        try:
            lib = ctypes.CDLL("libnvidia-ml.so.1")
            _nvml = lib if lib.nvmlInit_v2() == 0 else False
        except (OSError, AttributeError):
            _nvml = False
    return _nvml or None


class NvidiaGpu:
    vendor = "NVIDIA"

    def __init__(self, lib, index):
        handle = ctypes.c_void_p()
        if lib.nvmlDeviceGetHandleByIndex_v2(index, ctypes.byref(handle)) != 0:
            raise OSError("no NVIDIA device %d" % index)
        buf = ctypes.create_string_buffer(96)
        lib.nvmlDeviceGetName(handle, buf, 96)
        self.name = buf.value.decode(errors="replace").replace("NVIDIA ", "")
        self.id = "nvidia:%d" % index
        self._lib, self._h = lib, handle

    def read(self):
        lib, h = self._lib, self._h
        out = {"percent": None, "temp": None, "freq": None,
               "vram_used": None, "vram_total": None}
        util, mem, temp = _NvUtilization(), _NvMemory(), ctypes.c_uint()
        if lib.nvmlDeviceGetUtilizationRates(h, ctypes.byref(util)) == 0:
            out["percent"] = float(util.gpu)
        if lib.nvmlDeviceGetMemoryInfo(h, ctypes.byref(mem)) == 0:
            out["vram_used"], out["vram_total"] = mem.used, mem.total
        if lib.nvmlDeviceGetTemperature(h, 0, ctypes.byref(temp)) == 0:
            out["temp"] = float(temp.value)
        return out


def _nvidia_gpus():
    lib = _load_nvml()
    if lib is None:
        return []
    count = ctypes.c_uint()
    if lib.nvmlDeviceGetCount_v2(ctypes.byref(count)) != 0:
        return []
    gpus = []
    for i in range(count.value):
        try:
            gpus.append(NvidiaGpu(lib, i))
        except OSError:
            pass
    return gpus


# ------------------------------------------------------------- perf (Intel)

_PERF_SYSCALL = {"x86_64": 298, "i386": 336, "i686": 336, "aarch64": 241,
                 "riscv64": 241, "armv7l": 364, "ppc64le": 319}


def perf_event_open(type_, config, pid=-1, cpu=0):
    """Open a perf counter and return its fd; raises OSError."""
    nr = _PERF_SYSCALL.get(platform.machine())
    if nr is None:
        raise OSError(errno.ENOSYS, "perf_event_open: unknown architecture")
    attr = ctypes.create_string_buffer(128)       # struct perf_event_attr
    struct.pack_into("IIQ", attr, 0, type_, 128, config)
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.syscall(ctypes.c_long(nr), attr, ctypes.c_int(pid), ctypes.c_int(cpu),
                      ctypes.c_int(-1), ctypes.c_ulong(0))
    if fd < 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))
    return fd


class _I915Busy:
    """Render-engine busy time from the i915 PMU, as a percentage."""

    def __init__(self, slot):
        base = None
        for name in ("i915_" + slot.replace(":", "_"), "i915"):
            p = "/sys/bus/event_source/devices/" + name
            if os.path.isdir(p):
                base = p
                break
        if base is None:
            raise OSError(errno.ENOENT, "no i915 PMU")
        type_ = int(_read(base + "/type"))
        event = _read(base + "/events/rcs0-busy") or ""
        config = int(event.split("config=")[1].split(",")[0], 16)
        cpu = int((_read(base + "/cpumask") or "0").split(",")[0].split("-")[0])
        self._fd = perf_event_open(type_, config, -1, cpu)
        self._last = (self._count(), time.monotonic_ns())

    def _count(self):
        return struct.unpack("Q", os.pread(self._fd, 8, 0))[0]

    def percent(self):
        count, now = self._count(), time.monotonic_ns()
        busy, dt = count - self._last[0], now - self._last[1]
        self._last = (count, now)
        return max(0.0, min(100.0, 100.0 * busy / dt)) if dt > 0 else None


# --------------------------------------------------------------- AMD/Intel

class SysfsGpu:
    def __init__(self, card, vendor):
        self.card = card
        self.dev = os.path.realpath(os.path.join(card, "device"))
        self.slot = os.path.basename(self.dev)            # 0000:03:00.0
        self.vendor = vendor
        self.id = "pci:" + self.slot
        self.name = (_read(os.path.join(self.dev, "product_name"))
                     or _lspci_name(self.slot) or "%s GPU" % vendor)
        self._temp_path = self._find_temp()
        self.busy_error = None
        self._busy = None
        if vendor == "Intel":
            try:
                self._busy = _I915Busy(self.slot)
            except (OSError, ValueError, IndexError) as e:
                self.busy_error = getattr(e, "errno", None)

    def _find_temp(self):
        inputs = sorted(glob.glob(os.path.join(self.dev, "hwmon", "hwmon*", "temp*_input")))
        for path in inputs:   # prefer the edge/package sensor when labelled
            label = _read(path.replace("_input", "_label")) or ""
            if label.lower() in ("edge", "pkg", "package", "gpu"):
                return path
        return inputs[0] if inputs else None

    @property
    def needs_permission(self):
        return self.vendor == "Intel" and self.busy_error in (errno.EACCES, errno.EPERM)

    def read(self):
        d, c = self.dev, self.card
        temp = _read(self._temp_path, int)
        if self.vendor == "AMD":
            percent = _read(os.path.join(d, "gpu_busy_percent"), float)
            freq = None
        else:
            percent = self._busy.percent() if self._busy else None
            freq = _first([
                os.path.join(c, "gt_act_freq_mhz"),                 # i915
                os.path.join(c, "gt", "gt0", "rps_act_freq_mhz"),   # i915, newer
                os.path.join(d, "tile0", "gt0", "freq0", "act_freq"),  # xe
            ])
        return {
            "percent": percent,
            "temp": temp / 1000 if temp is not None else None,
            "freq": freq,
            "vram_used": _read(os.path.join(d, "mem_info_vram_used"), int),
            "vram_total": _read(os.path.join(d, "mem_info_vram_total"), int),
        }


def _sysfs_gpus():
    gpus, seen = [], set()
    for card in sorted(glob.glob("/sys/class/drm/card[0-9]*")):
        if "-" in os.path.basename(card):
            continue  # connectors such as card1-HDMI-A-1
        vendor = _read(os.path.join(card, "device", "vendor"))
        slot = os.path.realpath(os.path.join(card, "device"))
        if slot in seen:
            continue
        if vendor == "0x1002" and os.path.exists(os.path.join(card, "device",
                                                              "gpu_busy_percent")):
            gpus.append(SysfsGpu(card, "AMD"))
        elif vendor == "0x8086":
            gpus.append(SysfsGpu(card, "Intel"))
        else:
            continue
        seen.add(slot)
    return gpus


# ------------------------------------------------------------------ public

def list_gpus():
    """All supported GPUs, best first: NVIDIA, then AMD by VRAM, then Intel."""
    amd_intel = _sysfs_gpus()
    amd = sorted((g for g in amd_intel if g.vendor == "AMD"),
                 key=lambda g: g.read()["vram_total"] or 0, reverse=True)
    intel = [g for g in amd_intel if g.vendor == "Intel"]
    return _nvidia_gpus() + amd + intel


def pick(gpus, wanted_id=None):
    for g in gpus:
        if g.id == wanted_id:
            return g
    return gpus[0] if gpus else None
