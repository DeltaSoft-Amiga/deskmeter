"""Disk health (SMART) through udisks2 on the system D-Bus.

udisks2 ships with every major desktop and reads SMART data as root on our
behalf, so no root rights or extra packages are needed. Works for SATA/ATA
drives (Drive.Ata) and NVMe drives (NVMe.Controller, udisks2 >= 2.10).

Each drive becomes:
  {"id", "model", "kind": "nvme"|"ata", "health": "ok"|"warning"|"failing",
   "issues": [str], "temp": °C or None, "hours": power-on hours or None,
   "wear": % of rated life used (NVMe) or None, "device": "/dev/nvme0n1", "selftest": ..., "rotational": bool}
"""

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

BUS_NAME = "org.freedesktop.UDisks2"
DRIVE = "org.freedesktop.UDisks2.Drive"
ATA = "org.freedesktop.UDisks2.Drive.Ata"
NVME = "org.freedesktop.UDisks2.NVMe.Controller"
BLOCK = "org.freedesktop.UDisks2.Block"

HEALTH_ORDER = {"ok": 0, "warning": 1, "failing": 2}


class SmartError(Exception):
    pass


def _bus():
    try:
        return Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except GLib.Error as e:
        raise SmartError(e.message) from e


def _call(bus, path, iface, method, args=None, timeout=5000):
    return bus.call_sync(BUS_NAME, path, iface, method, args, None,
                         Gio.DBusCallFlags.NONE, timeout, None).unpack()


def _kelvin(k):
    try:
        k = float(k)
    except (TypeError, ValueError):
        return None
    return round(k - 273.15, 1) if k > 200 else None   # 0 means "no sensor"


def _ata(props, issues):
    health = "ok"
    if props.get("SmartFailing"):
        health = "failing"
        issues.append("drive reports imminent failure")
    if props.get("SmartNumAttributesFailing", 0) > 0:
        health = "failing" if health == "failing" else "warning"
        issues.append(f"{props['SmartNumAttributesFailing']} attribute(s) failing")
    bad = props.get("SmartNumBadSectors", 0)
    if bad and bad > 0:
        health = "failing" if health == "failing" else "warning"
        issues.append(f"{bad} bad sector(s)")
    if props.get("SmartNumAttributesFailedInThePast", 0) > 0:
        issues.append(f"{props['SmartNumAttributesFailedInThePast']} attribute(s) failed before")
    secs = props.get("SmartPowerOnSeconds") or 0
    return health, _kelvin(props.get("SmartTemperature")), (secs // 3600) if secs else None


def _nvme(bus, path, props, issues):
    health = "ok"
    warnings = list(props.get("SmartCriticalWarning") or [])
    if warnings:
        health = "failing"
        issues.extend(f"critical warning: {w}" for w in warnings)
    wear = None
    try:
        attrs = _call(bus, path, NVME, "SmartGetAttributes",
                      GLib.Variant("(a{sv})", ({},)))[0]
    except GLib.Error:
        attrs = {}
    if attrs:
        wear = attrs.get("percent_used")
        spare, thresh = attrs.get("avail_spare"), attrs.get("spare_thresh")
        if spare is not None and thresh is not None and spare < thresh:
            health = "failing"
            issues.append(f"spare blocks low ({spare}%)")
        if wear is not None and wear >= 90:
            health = "failing" if health == "failing" else "warning"
            issues.append(f"{wear}% of rated life used")
        if attrs.get("media_errors"):
            health = "failing" if health == "failing" else "warning"
            issues.append(f"{attrs['media_errors']} media error(s)")
    temp = _kelvin(props.get("SmartTemperature"))
    if temp is not None and attrs.get("wctemp") and temp >= _kelvin(attrs["wctemp"]):
        health = "failing" if health == "failing" else "warning"
        issues.append("above warning temperature")
    return health, temp, props.get("SmartPowerOnHours"), wear


def read_drives():
    """All drives with SMART data. Raises SmartError if udisks2 is missing."""
    bus = _bus()
    try:
        objects = _call(bus, "/org/freedesktop/UDisks2",
                        "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0]
    except GLib.Error as e:
        raise SmartError(e.message) from e

    devices = {}
    for path, ifaces in objects.items():
        block = ifaces.get(BLOCK)
        if block and block.get("Drive", "/") != "/":
            dev = bytes(block.get("PreferredDevice") or block.get("Device") or b"")
            dev = dev.rstrip(b"\0").decode(errors="replace")
            devices.setdefault(block["Drive"], []).append(dev)

    drives = []
    for path, ifaces in objects.items():
        if DRIVE not in ifaces:
            continue
        drive = ifaces[DRIVE]
        issues = []
        if ATA in ifaces:
            ata = ifaces[ATA]
            if not ata.get("SmartSupported") or not ata.get("SmartEnabled"):
                continue
            kind, (health, temp, hours) = "ata", _ata(ata, issues)
            wear = None
        elif NVME in ifaces:
            nv = ifaces[NVME]
            if nv.get("SmartUpdated", 0) == 0:
                continue
            kind = "nvme"
            health, temp, hours, wear = _nvme(bus, path, nv, issues)
        else:
            continue
        status = (ifaces.get(ATA) or ifaces.get(NVME) or {}).get("SmartSelftestStatus")
        if status and status not in ("success", "inprogress", "aborted", "interrupted",
                                     "never", ""):
            health = "failing" if health == "failing" else "warning"
            issues.append(f"last self-test: {status}")
        names = sorted(devices.get(path, []), key=len)   # whole disk has the shortest name
        drives.append({
            "id": path, "model": drive.get("Model") or drive.get("Id") or "Disk",
            "kind": kind, "health": health, "issues": issues, "temp": temp,
            "hours": hours, "wear": wear, "device": names[0] if names else "",
            "selftest": status, "rotational": drive.get("RotationRate", 0) not in (0, -2),
        })
    drives.sort(key=lambda d: d["model"])
    return drives


def start_selftest(drive, callback):
    """Start a short self-test on a drive from read_drives().

    udisks2 asks for the admin password (polkit). callback(error or None)
    runs in the main loop.
    """
    try:
        bus = _bus()
    except SmartError as e:
        callback(str(e))
        return

    def finish(conn, res, *_):
        try:
            conn.call_finish(res)
            callback(None)
        except GLib.Error as e:
            callback(e.message)

    iface = NVME if drive["kind"] == "nvme" else ATA
    bus.call(BUS_NAME, drive["id"], iface, "SmartSelftestStart",
             GLib.Variant("(sa{sv})", ("short", {})), None,
             Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION, 120000, None, finish)
