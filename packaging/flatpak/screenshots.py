#!/usr/bin/env python3
"""Draw the screenshots for the AppStream metadata (Flathub, GNOME Software).

The widgets are drawn with DeskMeter's own renderer onto a plain backdrop,
using made-up readings, so the pictures show nothing of the machine they
were made on.

    python3 packaging/flatpak/screenshots.py [OUTDIR]   (default data/screenshots)
"""

import datetime
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))

import cairo  # noqa: E402

from deskmeter import themes  # noqa: E402
from deskmeter.render import HISTORY, WIDTH, Renderer  # noqa: E402

GiB = 1024 ** 3


def wave(base, amp, period, phase=0.0, n=HISTORY):
    return [max(0.0, base + amp * math.sin((i + phase) / period)
                + amp * 0.35 * math.sin((i + phase) / (period * 0.37)))
            for i in range(n)]


class DemoGpu:
    name = "Radeon RX 7800 XT"


class DemoHub:
    def __init__(self):
        today = datetime.date.today()
        self.cfg = {"clock_24h": True, "alerts": {"disk": {"limit": 90}},
                    "weather": {"place": "Athens", "units": "metric", "lat": 37.98}}
        self.gpu = DemoGpu()
        self.hist = {
            "cpu": wave(34, 14, 6), "gpu": wave(55, 20, 9, 3), "ram": wave(46, 2, 20),
            "vram": wave(38, 3, 15), "down": [v * 2.5e5 for v in wave(8, 7, 4)],
            "up": [v * 4e4 for v in wave(5, 4, 5, 2)],
            "read": [v * 6e5 for v in wave(5, 5, 3)], "write": [v * 3e5 for v in wave(4, 4, 4, 1)],
        }
        self.data = {
            "cpu": {"percent": 37.0, "temp": 58.0},
            "cores": [22, 41, 18, 63, 35, 12, 48, 27, 55, 30, 16, 44, 39, 21, 58, 25],
            "gpu": {"percent": 61.0, "temp": 64.0, "freq": 2124,
                    "vram_used": 6.1 * GiB, "vram_total": 16 * GiB},
            "mem": {"used": 14.6 * GiB, "total": 31.3 * GiB},
            "net": {"down": 2.4e6, "up": 3.1e5},
            "disks": {"read": 3.2e6, "write": 1.1e6, "mounts": [
                {"mount": "/", "device": "/dev/nvme0n1p2", "used": 168 * GiB, "total": 465 * GiB,
                 "percent": 36.1},
                {"mount": "/home", "device": "/dev/sda1", "used": 1.31e3 * GiB,
                 "total": 1.82e3 * GiB, "percent": 72.0}]},
            "battery": {"percent": 82, "plugged": False, "secsleft": 3 * 3600 + 40 * 60},
            "fans": [{"label": "CPU fan", "rpm": 1180}, {"label": "Case fan", "rpm": 760}],
            "procs": {
                "cpu": [{"name": "firefox", "cpu": 12.4, "mem": 1.6 * GiB},
                        {"name": "gnome-shell", "cpu": 4.1, "mem": 0.5 * GiB},
                        {"name": "code", "cpu": 3.2, "mem": 1.1 * GiB},
                        {"name": "pipewire", "cpu": 1.3, "mem": 0.03 * GiB},
                        {"name": "deskmeter", "cpu": 0.6, "mem": 0.06 * GiB}],
                "mem": [{"name": "firefox", "cpu": 12.4, "mem": 1.6 * GiB},
                        {"name": "code", "cpu": 3.2, "mem": 1.1 * GiB},
                        {"name": "thunderbird", "cpu": 0.4, "mem": 0.7 * GiB},
                        {"name": "gnome-shell", "cpu": 4.1, "mem": 0.5 * GiB},
                        {"name": "nautilus", "cpu": 0.1, "mem": 0.2 * GiB}]},
            "system": {"host": "workstation", "os": "Fedora Linux 45", "kernel": "6.18.4",
                       "uptime": 2 * 86400 + 5 * 3600, "load": (0.92, 0.75, 0.61)},
            "media": {"title": "Northern Lights", "artist": "The Example Band",
                      "player": "Rhythmbox", "status": "Playing", "position": 96,
                      "length": 241, "art": None, "can_next": True, "can_prev": True},
        }
        self.disp = {"cpu": 0.37, "gpu": 0.61, "ram": 0.47, "vram": 0.38, "net": 0.55,
                     "battery": 0.82}
        self.fan_max = {"CPU fan": 2200, "Case fan": 1400}
        self.smart = [
            {"model": "Samsung SSD 990 PRO 1TB", "device": "/dev/nvme0n1", "health": "ok",
             "temp": 41, "hours": 3120, "wear": 2, "issues": []},
            {"model": "WDC WD20EZBX-00AYRA0", "device": "/dev/sda", "health": "ok",
             "temp": 34, "hours": 11842, "wear": None, "issues": []}]
        self.smart_error = None
        self.weather = {
            "temp": 17.0, "cond": "partly", "is_day": True, "humidity": 62, "wind": 14,
            "rain_soon": None,
            "daily": [{"date": today + datetime.timedelta(days=i), "cond": c, "hi": hi, "lo": lo}
                      for i, (c, hi, lo) in enumerate([("partly", 19, 11), ("clear", 21, 12),
                                                       ("rain", 16, 10), ("cloudy", 18, 11)])],
        }
        self.weather_error = None
        self.vu = [0.62, 0.55]
        self.vu_peak = [0.78, 0.71]
        self.audio = type("A", (), {"error": None})()

    def alerting(self, _kind):
        return False


class DemoWidget:
    def __init__(self, hub, theme, indicators, opacity=0.9):
        self.hub = hub
        self.theme = themes.get(theme)
        self.opacity = opacity
        self.composited = True
        self.locked = False
        self.highlight = False
        self._ind = indicators

    def visible_indicators(self):
        return list(self._ind)


def widget_surface(hub, theme, indicators, scale):
    w = DemoWidget(hub, theme, indicators)
    r = Renderer(w)
    h = r.height()
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(WIDTH * scale), int(h * scale))
    cr = cairo.Context(surf)
    cr.scale(scale, scale)
    r.draw(cr)
    return surf


def backdrop(cr, width, height, top, bottom):
    g = cairo.LinearGradient(0, 0, width, height)
    g.add_color_stop_rgb(0, *top)
    g.add_color_stop_rgb(1, *bottom)
    cr.set_source(g)
    cr.paint()


def shot(path, widgets, bg, scale=2.0, margin=48, gap=36):
    surfs = [widget_surface(DemoHub(), t, ind, scale) for t, ind in widgets]
    width = sum(s.get_width() for s in surfs) + gap * (len(surfs) - 1) + 2 * margin
    height = max(s.get_height() for s in surfs) + 2 * margin
    out = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    cr = cairo.Context(out)
    backdrop(cr, width, height, *bg)
    x = margin
    for s in surfs:
        cr.set_source_surface(s, x, margin)
        cr.paint()
        x += s.get_width() + gap
    out.write_to_png(path)
    print(path, f"{width}x{height}")


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "screenshots")
    os.makedirs(outdir, exist_ok=True)
    dark = ((0.16, 0.20, 0.30), (0.33, 0.24, 0.36))
    light = ((0.78, 0.84, 0.90), (0.90, 0.86, 0.80))
    shot(os.path.join(outdir, "system.png"), [
        ("midnight", [("clock", "digital"), ("cpu", "graph"), ("gpu", "graph"),
                      ("ram", "bar"), ("net", "graph"), ("disk", "list")]),
        ("midnight", [("cpu", "ring"), ("gpu", "ring"), ("ram", "ring"),
                      ("cores", "columns"), ("smart", "list"), ("procs", "cpu")]),
    ], dark)
    shot(os.path.join(outdir, "weather-media.png"), [
        ("light", [("weather", "forecast"), ("clock", "analog"), ("battery", "bar")]),
        ("light", [("media", "card"), ("audio", "bar"), ("system", "list"), ("fans", "list")]),
    ], light)
    shot(os.path.join(outdir, "themes.png"), [
        ("neon", [("cpu", "gauge"), ("gpu", "gauge"), ("net", "graph")]),
        ("sunset", [("cpu", "graph"), ("ram", "graph"), ("disk", "graph")]),
        ("phosphor", [("cpu", "bar"), ("gpu", "bar"), ("ram", "bar"), ("vram", "bar"),
                      ("procs", "memory")]),
    ], dark)


if __name__ == "__main__":
    main()
