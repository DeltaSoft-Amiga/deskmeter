"""Smart alerts: desktop notifications when a reading crosses a limit.

An alert fires when its condition has held for a few readings in a row, then
stays quiet until the value has clearly recovered (hysteresis), and repeats
at most every COOLDOWN seconds. While an alert is active, its indicator is
drawn in red on the widget.
"""

import time

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from .i18n import _  # noqa: E402

SUSTAIN = 3          # readings in a row before firing
HYSTERESIS = 5       # units the value must recover by before re-arming
COOLDOWN = 15 * 60   # seconds between repeats of one alert


def notify(summary, body, urgent=False):
    """Send a desktop notification (org.freedesktop.Notifications)."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        hints = {"urgency": GLib.Variant("y", 2 if urgent else 1),
                 "desktop-entry": GLib.Variant("s", "deskmeter")}
        bus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                 "org.freedesktop.Notifications", "Notify",
                 GLib.Variant("(susssasa{sv}i)", ("DeskMeter", 0, "deskmeter", summary, body,
                                                 [], hints, -1)),
                 None, Gio.DBusCallFlags.NONE, 2000, None, None)
        return True
    except GLib.Error:
        return False


class _Rule:
    def __init__(self, key, indicator, above=True):
        self.key, self.indicator, self.above = key, indicator, above
        self.count = 0
        self.active = False
        self.last_fired = 0.0

    def update(self, value, limit):
        """Returns True when a notification should be sent now."""
        if value is None:
            self.count, self.active = 0, False
            return False
        over = value >= limit if self.above else value <= limit
        recovered = value < limit - HYSTERESIS if self.above else value > limit + HYSTERESIS
        if over:
            self.count += 1
        elif recovered:
            self.count, self.active = 0, False
        if self.count >= SUSTAIN and not self.active:
            self.active = True
            now = time.monotonic()
            if now - self.last_fired >= COOLDOWN or self.last_fired == 0:
                self.last_fired = now
                return True
        return False


class Alerts:
    def __init__(self):
        self.rules = {
            "cpu_temp": _Rule("cpu_temp", "cpu"),
            "gpu_temp": _Rule("gpu_temp", "gpu"),
            "ram": _Rule("ram", "ram"),
            "disk": _Rule("disk", "disk"),
            "battery": _Rule("battery", "battery", above=False),
        }
        self._smart_reported = {}     # drive id -> health already notified
        self._rain_reported = None    # date of the last rain alert
        self.active = set()           # indicator types drawn in red

    def check(self, cfg, data):
        acfg = cfg["alerts"]
        self.active = set()
        if not acfg.get("enabled", True):
            return

        def rule(key, value, title, body, urgent=False):
            r = self.rules[key]
            rc = acfg.get(key, {})
            if not rc.get("on"):
                r.count, r.active = 0, False
                return
            if r.update(value, rc.get("limit", 0)):
                notify(title, body, urgent)
            if r.active:
                self.active.add(r.indicator)

        cpu_t = data.get("cpu", {}).get("temp")
        rule("cpu_temp", cpu_t, _("CPU is hot"),
             _("CPU temperature is {0:.0f} °C.").format(cpu_t or 0), urgent=True)
        gpu_t = data.get("gpu", {}).get("temp")
        rule("gpu_temp", gpu_t, _("GPU is hot"),
             _("GPU temperature is {0:.0f} °C.").format(gpu_t or 0), urgent=True)
        mem = data.get("mem")
        ram = 100 * mem["used"] / mem["total"] if mem else None
        rule("ram", ram, _("Memory almost full"),
             _("{0:.0f}% of RAM is in use.").format(ram or 0))
        disks = data.get("disks", {}).get("mounts") or []
        fullest = max(disks, key=lambda m: m["percent"], default=None)
        rule("disk", fullest["percent"] if fullest else None, _("Disk almost full"),
             _("{0} is {1:.0f}% full.").format(fullest["mount"], fullest["percent"])
             if fullest else "")
        bat = data.get("battery")
        level = bat["percent"] if bat and not bat["plugged"] else None
        rule("battery", level, _("Battery low"),
             _("Battery is at {0:.0f}%.").format(level or 0), urgent=True)

        self._check_smart(acfg, data.get("smart"))
        self._check_rain(acfg, data.get("weather"))

    def _check_smart(self, acfg, drives):
        if not acfg.get("smart", {}).get("on") or not drives:
            return
        for d in drives:
            if d["health"] != "ok":
                self.active.add("smart")
            before = self._smart_reported.get(d["id"], "ok")
            if d["health"] != "ok" and d["health"] != before:
                failing = d["health"] == "failing"
                title = (_("Disk failing: {0}") if failing else _("Disk warning: {0}")).format(
                    d["model"])
                notify(title, "; ".join(d["issues"]) or d["health"], urgent=failing)
            self._smart_reported[d["id"]] = d["health"]

    def _check_rain(self, acfg, wx):
        rc = acfg.get("rain", {})
        if not rc.get("on") or not wx:
            return
        soon = wx.get("rain_soon")
        if not soon or soon["prob"] < rc.get("limit", 60):
            return
        self.active.add("weather")
        today = time.strftime("%Y-%m-%d %H")
        if self._rain_reported and self._rain_reported[:10] == today[:10]:
            return   # at most one rain alert a day
        self._rain_reported = today
        if soon["hours"] <= 0:
            when = _("now")
        else:
            when = _("in about {0} h").format(soon["hours"])
        notify(_("Rain expected"), _("{0}% chance of rain {1}.").format(soon["prob"], when))
