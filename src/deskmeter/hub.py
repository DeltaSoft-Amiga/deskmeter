"""Collects every reading once and shares it with all desktop widgets.

Only what some widget shows (or an alert watches) is read, so hidden
indicators cost nothing.
"""

import collections
import threading
import time
import traceback

from gi.repository import GLib

from . import alerts, audio, gpu, media, sensors, smart, weather
from .render import HISTORY, TILE_STYLES, log_frac

SMART_INTERVAL = 10 * 60     # seconds
SMART_RETRY = 60


class Hub:
    def __init__(self, cfg, save):
        self.cfg = cfg
        self.save = save
        self.widgets = []

        self.cpu = sensors.Cpu()
        self.gpus = gpu.list_gpus()
        self.gpu = gpu.pick(self.gpus, cfg["gpu"])
        self.net = sensors.Net()
        self.disks = sensors.Disks()
        self.procs = sensors.Processes()
        self.audio = audio.AudioLevel()
        self.media = media.Media()
        self.media.on_art_loaded = self.redraw
        self.alerts = alerts.Alerts()
        self.has_battery = sensors.read_battery() is not None
        self._battery_t = None        # last reading
        self.has_fans = bool(sensors.read_fans())

        self.data = {}
        self.hist = {k: collections.deque(maxlen=HISTORY) for k in
                     ("cpu", "gpu", "ram", "vram", "down", "up", "read", "write")}
        self.disp = {}                # smoothed values for rings and needles
        self.vu = [0.0, 0.0]
        self.vu_peak = [0.0, 0.0]
        self._vu_hold = [0, 0]
        self.fan_max = {}

        self.weather = None
        self.weather_error = None
        self._weather_busy = False
        self.smart = None
        self.smart_error = None
        self._smart_busy = False

        self._tick_id = self._anim_id = self._weather_id = self._smart_id = 0

    # ------------------------------------------------------------- queries

    def needed(self):
        """Indicator types shown by at least one widget."""
        return {t for w in self.widgets for t, _s in w.visible_indicators()}

    def available(self, kind):
        if kind == "gpu":
            return self.gpu is not None
        if kind == "vram":
            return self.gpu is not None and bool(self.data.get("gpu", {}).get("vram_total"))
        if kind == "audio":
            return audio.available()
        if kind == "battery":
            return self.has_battery
        if kind == "fans":
            return self.has_fans
        return True

    def alerting(self, kind):
        return kind in self.alerts.active

    # ------------------------------------------------------------ lifecycle

    def start(self):
        self.tick()
        self.reconfigure()

    def reconfigure(self):
        """Call after any settings change."""
        if self._tick_id:
            GLib.source_remove(self._tick_id)
        self._tick_id = GLib.timeout_add(int(self.cfg["interval"] * 1000), self.tick)

        needed = self.needed()
        if "audio" in needed and not self.audio.running:
            self.audio.start()
        elif "audio" not in needed and self.audio.running:
            self.audio.stop()

        animate = any(w.needs_animation() for w in self.widgets)
        if animate and not self._anim_id:
            self._anim_id = GLib.timeout_add(33, self._animate)
        elif not animate and self._anim_id:
            GLib.source_remove(self._anim_id)
            self._anim_id = 0

        self._restart_weather()
        if not self._smart_id and self._wants_smart():
            self._refresh_smart()
            self._smart_id = GLib.timeout_add_seconds(SMART_INTERVAL, self._refresh_smart)

        for w in self.widgets:
            w.relayout()

    def set_gpu(self, gpu_id):
        self.cfg["gpu"] = gpu_id
        self.gpu = gpu.pick(self.gpus, gpu_id)
        self.data.pop("gpu", None)
        self.hist["gpu"].clear()
        self.hist["vram"].clear()
        self.tick()
        self.reconfigure()

    def shutdown(self):
        self.audio.stop()

    def redraw(self):
        for w in self.widgets:
            w.area.queue_draw()

    # ----------------------------------------------------------------- tick

    def tick(self):
        try:
            self._read_all()
        except Exception:  # noqa: BLE001 - GLib never calls a failed timer again
            traceback.print_exc()
        return True

    def _read_all(self):
        needed = self.needed()
        d = self.data
        cpu = self.cpu.read()
        d["cpu"] = cpu
        self.hist["cpu"].append(cpu["percent"])
        mem = sensors.read_memory()
        d["mem"] = mem
        self.hist["ram"].append(100 * mem["used"] / mem["total"])

        if self.gpu is not None:
            try:
                g = self.gpu.read()
            except OSError:
                g = {}
            had_vram = bool(d.get("gpu", {}).get("vram_total"))
            d["gpu"] = g
            self.hist["gpu"].append(g.get("percent") or 0.0)
            if g.get("vram_total"):
                self.hist["vram"].append(100 * (g.get("vram_used") or 0) / g["vram_total"])
            if had_vram != bool(g.get("vram_total")):
                GLib.idle_add(self.reconfigure)

        n = self.net.read()
        d["net"] = n
        self.hist["down"].append(n["down"])
        self.hist["up"].append(n["up"])

        dk = self.disks.read(self.cfg["disks"].get("mounts"))
        d["disks"] = dk
        self.hist["read"].append(dk["read"])
        self.hist["write"].append(dk["write"])

        if "cores" in needed:
            d["cores"] = sensors.read_cores()
        if "procs" in needed:
            d["procs"] = self.procs.read()
        if self.has_battery:
            now = time.monotonic()
            every = self.cfg.get("battery_interval") or 0
            if self._battery_t is None or now - self._battery_t >= every - 0.1:
                d["battery"] = sensors.read_battery()
                self._battery_t = now
        if "fans" in needed:
            d["fans"] = sensors.read_fans()
            for f in d["fans"]:
                self.fan_max[f["label"]] = max(self.fan_max.get(f["label"], 1500), f["rpm"])
        if "system" in needed:
            d["system"] = sensors.read_system()
        if "media" in needed:
            d["media"] = self.media.read()
        d["smart"] = self.smart
        d["weather"] = self.weather

        self.alerts.check(self.cfg, d)
        if not self._anim_id:
            self.redraw()
        else:
            for w in self.widgets:
                if not w.needs_animation():
                    w.area.queue_draw()

    def _animate(self):
        for i in range(2):
            target = self.audio.peaks[i]
            self.vu[i] = target if target > self.vu[i] else max(target, self.vu[i] - 0.025)
            if self.vu[i] >= self.vu_peak[i]:
                self.vu_peak[i], self._vu_hold[i] = self.vu[i], 30
            elif self._vu_hold[i] > 0:
                self._vu_hold[i] -= 1
            else:
                self.vu_peak[i] = max(0.0, self.vu_peak[i] - 0.015)
        targets = self.targets()
        for k, v in targets.items():
            cur = self.disp.get(k, v)
            self.disp[k] = cur + (v - cur) * 0.18
        for w in self.widgets:
            if w.needs_animation():
                w.area.queue_draw()
        return True

    def targets(self):
        """0..1 values that rings and needles move towards."""
        d = self.data
        t = {"cpu": d.get("cpu", {}).get("percent", 0) / 100}
        g = d.get("gpu", {})
        t["gpu"] = (g.get("percent") or 0) / 100
        t["vram"] = (g.get("vram_used") or 0) / g["vram_total"] if g.get("vram_total") else 0
        m = d.get("mem")
        t["ram"] = m["used"] / m["total"] if m else 0
        n = d.get("net", {"down": 0, "up": 0})
        t["net"], t["net_up"] = log_frac(n["down"]), log_frac(n["up"])
        b = d.get("battery")
        t["battery"] = b["percent"] / 100 if b else 0
        return t

    # -------------------------------------------------------------- weather

    def _wants_weather(self):
        wc = self.cfg["weather"]
        if wc.get("lat") is None:
            return False
        rain = self.cfg["alerts"].get("rain", {}).get("on") and self.cfg["alerts"]["enabled"]
        return "weather" in self.needed() or bool(rain)

    def _restart_weather(self):
        if self._weather_id:
            GLib.source_remove(self._weather_id)
            self._weather_id = 0
        if not self._wants_weather():
            return
        minutes = max(10, int(self.cfg["weather"].get("interval") or 15))
        self._weather_id = GLib.timeout_add_seconds(minutes * 60, self.refresh_weather)
        if self.weather is None:
            self.refresh_weather()

    def refresh_weather(self):
        if self._weather_busy:
            return True
        self._weather_busy = True
        wcfg = dict(self.cfg["weather"])

        def work():
            try:
                result, err = weather.fetch(wcfg), None
            except weather.WeatherError as e:
                result, err = None, str(e)
            GLib.idle_add(self._weather_done, result, err)

        threading.Thread(target=work, daemon=True).start()
        return True

    def _weather_done(self, result, err):
        self._weather_busy = False
        if result is not None:
            self.weather, self.weather_error = result, None
        else:
            self.weather_error = err   # keep showing the last good reading
        self.data["weather"] = self.weather
        self.redraw()
        return False

    def weather_changed(self):
        self.weather, self.weather_error = None, None
        self._restart_weather()
        self.redraw()

    # ---------------------------------------------------------------- SMART

    def _wants_smart(self):
        a = self.cfg["alerts"]
        return "smart" in self.needed() or (a["enabled"] and a.get("smart", {}).get("on"))

    def _refresh_smart(self):
        if self._smart_busy:
            return True
        self._smart_busy = True

        def work():
            try:
                drives, err = smart.read_drives(), None
            except smart.SmartError as e:
                drives, err = None, str(e)
            GLib.idle_add(self._smart_done, drives, err)

        threading.Thread(target=work, daemon=True).start()
        return True

    def _smart_done(self, drives, err):
        self._smart_busy = False
        if drives is not None:
            self.smart, self.smart_error = drives, None
        else:
            self.smart_error = err
            GLib.timeout_add_seconds(SMART_RETRY, lambda: self._refresh_smart() and False)
        self.data["smart"] = self.smart
        self.redraw()
        return False

    def refresh_smart_now(self):
        self._refresh_smart()


def needs_animation(indicators):
    return any(t == "audio" or s in TILE_STYLES for t, s in indicators)
