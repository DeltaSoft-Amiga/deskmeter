"""Lays out and draws one widget's indicators, each in its own style.

Consecutive indicators drawn as tiles (ring, gauge, analog clock) are placed
side by side; everything else takes a full row.
"""

import datetime
import math

import cairo

from .i18n import _
from .painter import (AMBER, GREEN, HISTORY, RED, Painter, fmt_clock,  # noqa: F401
                      fmt_duration, fmt_gib, fmt_rate, fmt_rate_short, fmt_size, join,
                      log_frac, rounded_rect)
from .weather import COND_TEXT

WIDTH = 260
PAD = 14
GAP = 11
HEADER_H = 17
GRAPH_H = 30
BAR_H = 7
LINE_H = 18
ROW_H = 14
TILE_GAP = 8
MAX_TILES_PER_ROW = 3
CARD_H = 50
FORECAST_H = CARD_H + 10 + 46

# Every indicator type, in the order offered to the user.
TYPES = ("clock", "weather", "cpu", "cores", "gpu", "ram", "vram", "net", "disk",
         "smart", "battery", "fans", "procs", "system", "media", "audio")
STYLES = {
    "clock": ("digital", "analog", "bar"),
    "weather": ("card", "bar", "forecast"),
    "cpu": ("graph", "bar", "ring", "gauge"),
    "cores": ("columns", "grid"),
    "gpu": ("graph", "bar", "ring", "gauge"),
    "ram": ("graph", "bar", "ring", "gauge"),
    "vram": ("graph", "bar", "ring", "gauge"),
    "net": ("graph", "bar", "ring", "gauge"),
    "disk": ("list", "graph"),
    "smart": ("list", "bar"),
    "battery": ("bar", "ring", "gauge"),
    "fans": ("list",),
    "procs": ("cpu", "memory"),
    "system": ("list", "bar"),
    "media": ("card", "bar"),
    "audio": ("bar", "gauge"),
}
NAMES = {"clock": "Clock", "weather": "Weather", "cpu": "CPU", "cores": "CPU cores",
         "gpu": "GPU", "ram": "RAM", "vram": "VRAM", "net": "Network", "disk": "Disks",
         "smart": "Disk health (SMART)", "battery": "Battery", "fans": "Fans",
         "procs": "Top processes", "system": "System info", "media": "Now playing",
         "audio": "Audio level"}
LABELS = {"clock": "CLOCK", "weather": "WEATHER", "cores": "CORES", "net": "NET",
          "disk": "DISKS", "smart": "DISK HEALTH", "battery": "BATTERY", "fans": "FANS",
          "procs": "TOP PROCESSES", "system": "SYSTEM", "media": "NOW PLAYING",
          "audio": "AUDIO"}
STYLE_NAMES = {"graph": "Graph", "bar": "Bar", "ring": "Ring", "gauge": "Gauge",
               "card": "Card", "forecast": "Forecast", "digital": "Digital",
               "analog": "Analog", "columns": "Columns", "grid": "Heat map", "list": "List",
               "cpu": "By CPU", "memory": "By memory"}
TILE_STYLES = ("ring", "gauge", "analog")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
          "Dec")
DAYS_FULL = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS_FULL = ("January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December")
HEALTH_COLOR = {"ok": GREEN, "warning": AMBER, "failing": RED}
HEALTH_TEXT = {"ok": "OK", "warning": "Warning", "failing": "Failing"}


def label(kind):
    return _(LABELS.get(kind, kind.upper()))


def default_style(kind):
    return STYLES[kind][0]


def short_date(d):
    return f"{_(WEEKDAYS[d.weekday()])} {d.day} {_(MONTHS[d.month - 1])}"


class Renderer:
    def __init__(self, widget):
        self.w = widget
        self.h = widget.hub
        self.hits = []   # clickable areas: (x, y, w, h, action)

    @property
    def t(self):
        return self.w.theme

    # ------------------------------------------------------------ metrics

    def metric(self, key):
        """frac (0..1), big (centre text), sub, header value."""
        d = self.h.data
        if key == "cpu":
            c = d.get("cpu", {})
            pct, temp = c.get("percent", 0.0), c.get("temp")
            t = f"{temp:.0f}°C" if temp is not None else ""
            return pct / 100, f"{pct:.0f}%", t, join(f"{pct:.0f}%", t)
        if key == "gpu":
            g = d.get("gpu", {})
            pct, temp, freq = g.get("percent"), g.get("temp"), g.get("freq")
            t = f"{temp:.0f}°C" if temp is not None else ""
            if pct is None:
                big = f"{freq}" if freq else "—"
                sub = "MHz" if freq else t
                head = join(f"{freq} MHz" if freq else None, t) or _("unavailable")
                return 0.0, big, sub, head
            return pct / 100, f"{pct:.0f}%", t, join(f"{pct:.0f}%", t)
        if key in ("ram", "vram"):
            if key == "ram":
                m = d.get("mem", {"used": 0, "total": 1})
                used, total = m["used"], m["total"]
            else:
                g = d.get("gpu", {})
                used, total = g.get("vram_used") or 0, g.get("vram_total") or 1
            frac = used / total if total else 0
            return (frac, f"{frac * 100:.0f}%", f"{fmt_gib(used)}/{fmt_gib(total)}G",
                    f"{fmt_gib(used)} / {fmt_gib(total)} GiB")
        if key == "net":
            n = d.get("net", {"down": 0, "up": 0})
            return (log_frac(n["down"]), "↓" + fmt_rate_short(n["down"]),
                    "↑" + fmt_rate_short(n["up"]), None)
        if key == "battery":
            b = d.get("battery") or {"percent": 0, "plugged": True, "secsleft": None,
                                      "state": "plugged in"}
            if b["plugged"]:
                state = _(b["state"])      # charging, not charging, full, plugged in
            else:
                state = (_("{0} left").format(fmt_duration(b["secsleft"]))
                         if b["secsleft"] else _("on battery"))
            return b["percent"] / 100, f"{b['percent']:.0f}%", state, \
                join(f"{b['percent']:.0f}%", state)
        return 0.0, "", "", ""

    def color(self, key):
        if self.h.alerting(key):
            return RED
        t = self.t
        return {"cpu": t.cpu, "cores": t.cpu, "gpu": t.gpu, "ram": t.ram, "vram": t.vram,
                "net": t.down, "audio": t.audio, "weather": t.up, "clock": t.text,
                "disk": t.up, "smart": t.gpu, "battery": t.gpu, "fans": t.cpu,
                "procs": t.ram, "system": t.dim, "media": t.ram}.get(key, t.text)

    # ------------------------------------------------------------- layout

    def blocks(self):
        out, row = [], []

        def flush():
            if not row:
                return
            nrows = math.ceil(len(row) / MAX_TILES_PER_ROW)
            per = math.ceil(len(row) / nrows)
            for i in range(0, len(row), per):   # same tile size in every row
                out.append(("tiles", (row[i:i + per], per)))
            row.clear()

        for kind, style in self.w.visible_indicators():
            if style in TILE_STYLES and kind != "audio":   # audio gauge = full-width VU
                row.append((kind, style))
            else:
                flush()
                out.append((kind, style))
        flush()
        return out

    @staticmethod
    def _tile_geometry(n, style):
        inner = WIDTH - 2 * PAD
        tw = (inner - TILE_GAP * (n - 1)) / n
        if style in ("ring", "analog"):
            r = min(tw / 2 - 6, 34 if style == "ring" else 38)
            return tw, r, 2 * r + 6 + 26
        r = min(tw / 2 - 2, 46)
        return tw, r, 2 + 1.5 * r + 8 + 26

    def _list_len(self, kind):
        d = self.h.data
        if kind == "disk":
            return max(1, len(d.get("disks", {}).get("mounts") or []))
        if kind == "smart":
            return max(1, len(self.h.smart or []))
        if kind == "fans":
            return max(1, len(d.get("fans") or []))
        return 1

    def block_height(self, block):
        kind, style = block
        if kind == "tiles":
            items, per = style
            return max(self._tile_geometry(per, s)[2] for _k, s in items)
        if style == "bar" and kind != "audio":
            return LINE_H
        head = HEADER_H + 4
        return {
            "clock": 40,
            "weather": FORECAST_H if style == "forecast" else CARD_H,
            "cores": head + (GRAPH_H if style == "columns" else self._grid_rows() * 12 - 2),
            "disk": head + (GRAPH_H + 6 if style == "graph" else 0)
            + self._list_len("disk") * LINE_H,
            "smart": head + self._list_len("smart") * 30 - 4,
            "fans": head + self._list_len("fans") * LINE_H,
            "procs": head + 5 * ROW_H,
            "system": head + 4 * ROW_H,
            "media": 58,
            "audio": head + (56 if style == "gauge" else BAR_H * 2 + 4),
        }.get(kind, head + GRAPH_H)

    def _grid_rows(self):
        n = len(self.h.data.get("cores") or [0])
        return math.ceil(n / min(16, n))

    def height(self):
        blocks = self.blocks()
        if not blocks:
            return PAD * 2 + HEADER_H
        return PAD * 2 + sum(self.block_height(b) for b in blocks) + GAP * (len(blocks) - 1)

    # --------------------------------------------------------------- draw

    def draw(self, cr):
        w_, t = self.w, self.t
        p = Painter(cr, t)
        self.hits = []
        w, h = WIDTH, self.height()

        alpha = w_.opacity * t.bg_alpha if w_.composited else 1.0
        radius = t.radius if w_.composited else 0
        rounded_rect(cr, 0.5, 0.5, w - 1, h - 1, radius)
        if t.gradient_bg:
            grad = cairo.LinearGradient(0, 0, 0, h)
            grad.add_color_stop_rgba(0, *t.bg, alpha)
            grad.add_color_stop_rgba(1, *t.gradient_bg, alpha)
            cr.set_source(grad)
        else:
            cr.set_source_rgba(*t.bg, alpha)
        cr.fill_preserve()
        p.rgba(t.border, max(w_.opacity, 0.3) if w_.composited else 1.0)
        cr.set_line_width(1)
        cr.stroke()

        blocks = self.blocks()
        if not blocks:
            p.text(w / 2, h / 2, _("Right-click → Settings…"), t.dim, 8, align="center",
                   valign="middle")
        y = PAD
        inner = w - 2 * PAD
        for block in blocks:
            kind, style = block
            if kind == "tiles":
                self._draw_tiles(p, PAD, y, inner, style)
            else:
                getattr(self, f"_draw_{kind}")(p, PAD, y, inner, style)
            y += self.block_height(block) + GAP

        if w_.locked:
            self._draw_lock(p, w - 13, 6)
        if w_.highlight:
            rounded_rect(cr, 1.5, 1.5, w - 3, h - 3, radius)
            p.stroke(t.cpu, 2)

    def hit(self, x, y):
        for hx, hy, hw, hh, action in self.hits:
            if hx <= x <= hx + hw and hy <= y <= hy + hh:
                return action
        return None

    # ----------------------------------------------------------- helpers

    def _header(self, p, x, y, w, key, value=None, extra=None, value_color=None):
        lw = p.text(x, y, label(key), self.color(key), 9.5, bold=True)
        vw = 0
        if value:
            vw = p.text(x + w, y + 1, value, value_color or self.t.text, 8.5, align="right")
        if extra:
            room = w - lw - vw - 16
            if room > 20:
                p.text(x + lw + 7, y + 2, extra, self.t.dim, 7.5, max_width=room)

    def _line(self, p, x, y, w, key, frac, value, color=None, name=None, name_w=None):
        """One-line bar: name, bar, value."""
        mid = y + LINE_H / 2
        if name_w is None:
            name_w = max(44, len(name if name is not None else label(key)) * 7 + 8)
        p.text(x, mid, name if name is not None else label(key), color or self.color(key),
               8.5, bold=name is None, valign="middle", max_width=name_w - 4)
        vw = p.text(x + w, mid, value, self.t.text, 8, align="right", valign="middle")
        p.bar(x + name_w, mid - 3, max(10, w - name_w - vw - 8), 6, frac,
              color or self.color(key))

    # -------------------------------------------------- cpu gpu ram vram net

    def _draw_graph_metric(self, p, x, y, w, key):
        gy = y + HEADER_H + 4
        if key == "net":
            n = self.h.data.get("net", {"down": 0, "up": 0})
            p.text(x, y, label(key), self.color("net"), 9.5, bold=True)
            uw = p.text(x + w, y + 1, f"↑ {fmt_rate(n['up'])}", self.t.up, 8.5, align="right")
            p.text(x + w - uw - 10, y + 1, f"↓ {fmt_rate(n['down'])}", self.t.down, 8.5,
                   align="right")
            vmax = max(max(self.h.hist["down"], default=0), max(self.h.hist["up"], default=0),
                       50e3) * 1.1
            p.graph(x, gy, w, GRAPH_H, self.h.hist["down"], vmax, self.t.down)
            p.graph(x, gy, w, GRAPH_H, self.h.hist["up"], vmax, self.t.up, fill=False)
            return
        _f, _b, _s, head = self.metric(key)
        extra = self.h.gpu.name if key == "gpu" and self.h.gpu else None
        self._header(p, x, y, w, key, head, extra)
        p.graph(x, gy, w, GRAPH_H, self.h.hist[key], 100, self.color(key))

    def _draw_bar_metric(self, p, x, y, w, key):
        if key == "net":
            n = self.h.data.get("net", {"down": 0, "up": 0})
            mid = y + LINE_H / 2
            p.text(x, mid, label(key), self.color(key), 8.5, bold=True, valign="middle")
            uw = p.text(x + w, mid, f"↑{fmt_rate_short(n['up'])}", self.t.up, 8,
                        align="right", valign="middle")
            dw = p.text(x + w - uw - 6, mid, f"↓{fmt_rate_short(n['down'])}", self.t.down, 8,
                        align="right", valign="middle")
            bw = w - 44 - uw - dw - 14
            p.bar(x + 44, mid - 4, bw, 3, log_frac(n["down"]), self.t.down)
            p.bar(x + 44, mid + 1, bw, 3, log_frac(n["up"]), self.t.up)
            return
        frac, big, sub, head = self.metric(key)
        value = head if key in ("cpu", "gpu", "battery") else f"{big} {sub}"
        self._line(p, x, y, w, key, frac, value)

    def _metric(self, p, x, y, w, style, key):
        if style == "graph":
            self._draw_graph_metric(p, x, y, w, key)
        else:
            self._draw_bar_metric(p, x, y, w, key)

    def _draw_cpu(self, p, x, y, w, style):
        self._metric(p, x, y, w, style, "cpu")

    def _draw_gpu(self, p, x, y, w, style):
        self._metric(p, x, y, w, style, "gpu")

    def _draw_ram(self, p, x, y, w, style):
        self._metric(p, x, y, w, style, "ram")

    def _draw_vram(self, p, x, y, w, style):
        self._metric(p, x, y, w, style, "vram")

    def _draw_net(self, p, x, y, w, style):
        self._metric(p, x, y, w, style, "net")

    def _draw_battery(self, p, x, y, w, style):
        self._draw_bar_metric(p, x, y, w, "battery")

    # ---------------------------------------------------------------- tiles

    def _draw_tiles(self, p, x, y, w, arg):
        items, per = arg
        tw = self._tile_geometry(per, "ring")[0]
        x += (w - (len(items) * tw + (len(items) - 1) * TILE_GAP)) / 2  # centre short rows
        for i, (key, style) in enumerate(items):
            tw, r, _h = self._tile_geometry(per, style)
            tx = x + i * (tw + TILE_GAP)
            if style == "analog":
                self._draw_clock_tile(p, tx, y, tw, r)
            elif style == "ring":
                self._draw_ring_tile(p, tx, y, tw, r, key)
            else:
                self._draw_gauge_tile(p, tx, y, tw, r, key)

    def _tile_texts(self, p, cx, ly, title, color, sub):
        p.text(cx, ly, title, color, 8, bold=True, align="center")
        if sub:
            p.text(cx, ly + 13, sub, self.t.dim, 7, align="center", max_width=80)

    def _draw_ring_tile(self, p, x, y, tw, r, key):
        t, disp = self.t, self.h.disp
        cx, cy = x + tw / 2, y + r + 2
        thick = max(4, r * 0.17)
        frac, big, sub, _ = self.metric(key)
        if key == "net":
            p.ring(cx, cy, r, thick * 0.8, disp.get("net", 0), t.down)
            p.ring(cx, cy, r - thick * 1.2, thick * 0.6, disp.get("net_up", 0), t.up)
        else:
            p.ring(cx, cy, r, thick, disp.get(key, frac), self.color(key))
        p.text(cx, cy, big, t.text, 10 if r > 28 else 8.5, bold=True, align="center",
               valign="middle")
        self._tile_texts(p, cx, y + 2 * r + 6, label(key), self.color(key), sub)

    def _draw_gauge_tile(self, p, x, y, tw, r, key):
        t, disp = self.t, self.h.disp
        cx, cy = x + tw / 2, y + r + 2
        frac, big, sub, _ = self.metric(key)
        if key == "net":
            needles = [(disp.get("net", 0), t.down), (disp.get("net_up", 0), t.up)]
        else:
            needles = [(disp.get(key, frac), RED if t.name != "Phosphor" else t.up)]
        p.dial(cx, cy, r, needles, self.color(key))
        p.text(cx, cy + r * 0.45, big, t.text, 9.5 if r > 30 else 8, bold=True,
               align="center", valign="middle")
        self._tile_texts(p, cx, cy + r * 0.5 + 8, label(key), self.color(key), sub)

    def _draw_clock_tile(self, p, x, y, tw, r):
        now = datetime.datetime.now()
        cx, cy = x + tw / 2, y + r + 2
        p.clock_face(cx, cy, r, now, self.t.cpu)
        self._tile_texts(p, cx, y + 2 * r + 6, self._time_text(now), self.t.text,
                         short_date(now))

    # ---------------------------------------------------------------- clock

    def _time_text(self, now, seconds=False):
        if self.h.cfg.get("clock_24h", True):
            return now.strftime("%H:%M:%S" if seconds else "%H:%M")
        text = now.strftime("%I:%M:%S" if seconds else "%I:%M").lstrip("0")
        return f"{text} {'AM' if now.hour < 12 else 'PM'}"

    def _draw_clock(self, p, x, y, w, style):
        now = datetime.datetime.now()
        t = self.t
        if style == "bar":
            mid = y + LINE_H / 2
            p.text(x, mid, self._time_text(now), t.text, 10, bold=True, valign="middle")
            p.text(x + w, mid, short_date(now), t.dim, 8, align="right", valign="middle")
            return
        p.text(x, y - 2, self._time_text(now), t.text, 22, bold=True)
        p.text(x + w, y + 4, _(DAYS_FULL[now.weekday()]), t.cpu, 9, bold=True, align="right")
        p.text(x + w, y + 19, f"{now.day} {_(MONTHS_FULL[now.month - 1])} {now.year}", t.dim,
               8, align="right")

    # ---------------------------------------------------------------- cores

    def _draw_cores(self, p, x, y, w, style):
        cores = self.h.data.get("cores") or []
        avg = sum(cores) / len(cores) if cores else 0
        self._header(p, x, y, w, "cores",
                     _("{0} threads · avg {1:.0f}%").format(len(cores), avg))
        gy = y + HEADER_H + 4
        n = len(cores)
        if not n:
            return
        base = self.color("cores")
        if style == "columns":
            p.track(x, gy, w, GRAPH_H, 4)
            gap = 1 if n > 24 else 2
            cw = (w - gap * (n - 1)) / n
            for i, v in enumerate(cores):
                bh = max(1.0, (GRAPH_H - 2) * v / 100)
                p.cr.rectangle(x + i * (cw + gap), gy + GRAPH_H - 1 - bh, cw, bh)
                p.rgba(p.heat(v / 100, base))
                p.cr.fill()
            return
        cols = min(16, n)
        cw = (w - (cols - 1) * 2) / cols
        for i, v in enumerate(cores):
            r_, c_ = divmod(i, cols)
            rounded_rect(p.cr, x + c_ * (cw + 2), gy + r_ * 12, cw, 10, 2)
            p.rgba(p.heat(v / 100, base), 0.35 + 0.65 * min(1, v / 60 + 0.1))
            p.cr.fill()

    # ---------------------------------------------------------------- disks

    def _draw_disk(self, p, x, y, w, style):
        dk = self.h.data.get("disks", {"mounts": [], "read": 0, "write": 0})
        t = self.t
        p.text(x, y, label("disk"), self.color("disk"), 9.5, bold=True)
        ww = p.text(x + w, y + 1, f"W {fmt_rate(dk['write'])}", t.up, 8, align="right")
        p.text(x + w - ww - 10, y + 1, f"R {fmt_rate(dk['read'])}", t.down, 8, align="right")
        ly = y + HEADER_H + 4
        if style == "graph":
            vmax = max(max(self.h.hist["read"], default=0), max(self.h.hist["write"], default=0),
                       1e6) * 1.1
            p.graph(x, ly, w, GRAPH_H, self.h.hist["read"], vmax, t.down)
            p.graph(x, ly, w, GRAPH_H, self.h.hist["write"], vmax, t.up, fill=False)
            ly += GRAPH_H + 6
        mounts = dk.get("mounts") or []
        if not mounts:
            p.text(x, ly + LINE_H / 2, _("no disks"), t.dim, 8, valign="middle")
        limit = self.h.cfg["alerts"].get("disk", {}).get("limit", 90)
        for i, m in enumerate(mounts):
            color = RED if m["percent"] >= limit else self.color("disk")
            self._line(p, x, ly + i * LINE_H, w, "disk", m["percent"] / 100,
                       f"{m['percent']:.0f}% · {fmt_size(m['total'] - m['used'])} {_('free')}",
                       color=color, name=m["mount"], name_w=64)

    def _draw_smart(self, p, x, y, w, style):
        t, drives, err = self.t, self.h.smart, self.h.smart_error
        if style == "bar":
            mid = y + LINE_H / 2
            p.text(x, mid, label("smart"), self.color("smart"), 8.5, bold=True, valign="middle")
            if drives is None:
                p.text(x + w, mid, err or _("reading…"), t.dim, 8, align="right",
                       valign="middle", max_width=w - 100)
                return
            worst = max((d["health"] for d in drives), key=lambda h: ("ok", "warning",
                                                                       "failing").index(h),
                        default="ok")
            bad = sum(1 for d in drives if d["health"] != "ok")
            text = (_("{0} drives healthy").format(len(drives)) if not bad else
                    _("{0} of {1} need attention").format(bad, len(drives)))
            tw = p.text(x + w, mid, text, HEALTH_COLOR[worst], 8, align="right",
                        valign="middle")
            p.dot(x + w - tw - 8, mid, 3, HEALTH_COLOR[worst])
            return
        self._header(p, x, y, w, "smart")
        ly = y + HEADER_H + 4
        if drives is None:
            p.text(x, ly, err or _("reading…"), t.dim, 8, max_width=w)
            return
        if not drives:
            p.text(x, ly, _("no SMART-capable drives"), t.dim, 8)
            return
        for i, d in enumerate(drives):
            yy = ly + i * 30
            col = HEALTH_COLOR[d["health"]]
            p.dot(x + 4, yy + 7, 3.5, col)
            right = join(f"{d['temp']:.0f}°C" if d.get("temp") is not None else None)
            hw = p.text(x + w, yy, _(HEALTH_TEXT[d["health"]]), col, 8, bold=True,
                        align="right")
            tw = p.text(x + w - hw - 8, yy, right, t.text, 8, align="right") if right else 0
            p.text(x + 14, yy, d["model"], t.text, 8, max_width=w - 14 - hw - tw - 16)
            if d["issues"]:
                detail, dcol = d["issues"][0], col
            else:
                detail = join(
                    _("{0} h on").format(f"{d['hours']:,}") if d.get("hours") else None,
                    _("{0}% worn").format(d["wear"]) if d.get("wear") is not None else None,
                    d.get("device", "").replace("/dev/", ""))
                dcol = t.dim
            p.text(x + 14, yy + 13, detail, dcol, 7, max_width=w - 14)

    # --------------------------------------------------------- fans, procs

    def _draw_fans(self, p, x, y, w, style):
        fans = self.h.data.get("fans") or []
        self._header(p, x, y, w, "fans")
        ly = y + HEADER_H + 4
        for i, f in enumerate(fans):
            top = self.h.fan_max.get(f["label"], 1500)
            self._line(p, x, ly + i * LINE_H, w, "fans", f["rpm"] / top, f"{f['rpm']:.0f} rpm",
                       name=f["label"], name_w=70)

    def _draw_procs(self, p, x, y, w, style):
        procs = (self.h.data.get("procs") or {}).get("mem" if style == "memory" else "cpu", [])
        t = self.t
        self._header(p, x, y, w, "procs", _("by memory") if style == "memory"
                     else _("by CPU"), value_color=t.dim)
        ly = y + HEADER_H + 4
        top = max((r["mem"] if style == "memory" else r["cpu"] for r in procs), default=1) or 1
        for i, r in enumerate(procs):
            yy = ly + i * ROW_H
            val = r["mem"] if style == "memory" else r["cpu"]
            frac = val / top
            rounded_rect(p.cr, x, yy + 1, w * frac, ROW_H - 2, 3)
            p.rgba(self.color("procs"), 0.16)
            p.cr.fill()
            text = fmt_size(val) if style == "memory" else f"{val:.1f}%"
            vw = p.text(x + w - 3, yy + ROW_H / 2, text, t.text, 7.5, align="right",
                        valign="middle")
            p.text(x + 4, yy + ROW_H / 2, r["name"], t.text, 7.5, valign="middle",
                   max_width=w - vw - 14)

    # --------------------------------------------------------------- system

    def _draw_system(self, p, x, y, w, style):
        s = self.h.data.get("system") or {}
        t = self.t
        load = s.get("load")
        load_txt = " ".join(f"{v:.2f}" for v in load) if load else "—"
        up = _("up {0}").format(fmt_duration(s.get("uptime", 0)))
        if style == "bar":
            mid = y + LINE_H / 2
            lw = p.text(x, mid, label("system"), self.color("system"), 8.5, bold=True,
                        valign="middle")
            p.text(x + w, mid, join(up, _("load {0}").format(load_txt.split(" ")[0])),
                   t.text, 8, align="right", valign="middle", max_width=w - lw - 10)
            return
        self._header(p, x, y, w, "system", s.get("host", ""), value_color=t.dim)
        rows = ((_("System"), s.get("os", "")), (_("Kernel"), s.get("kernel", "")),
                (_("Uptime"), fmt_duration(s.get("uptime", 0))), (_("Load"), load_txt))
        ly = y + HEADER_H + 4
        for i, (k, v) in enumerate(rows):
            yy = ly + i * ROW_H + ROW_H / 2
            kw = p.text(x, yy, k, t.dim, 7.5, valign="middle")
            p.text(x + w, yy, v, t.text, 7.5, align="right", valign="middle",
                   max_width=w - kw - 10)

    # ---------------------------------------------------------------- media

    def _media_buttons(self, p, right, cy, size, m):
        """Prev / play-pause / next from right to left. Returns used width."""
        t = self.t
        playing = m.get("status") == "Playing"
        specs = (("Next", "next", m.get("can_next", True)),
                 ("PlayPause", "pause" if playing else "play", True),
                 ("Previous", "prev", m.get("can_prev", True)))
        x = right
        for action, icon, enabled in specs:
            bx = x - size
            if icon in ("play", "pause"):
                p.dot(bx + size / 2, cy, size / 2 + 2, self.color("media"))
                p.media_icon(bx + size / 2, cy, size * 0.55, icon, (0.05, 0.05, 0.08))
            else:
                p.media_icon(bx + size / 2, cy, size * 0.6, icon,
                             t.text if enabled else t.dim)
            if enabled:
                self.hits.append((bx - 2, cy - size / 2 - 3, size + 4, size + 6, action))
            x = bx - 8
        return right - x

    def _draw_media(self, p, x, y, w, style):
        m, t = self.h.data.get("media"), self.t
        if style == "bar":
            mid = y + LINE_H / 2
            if not m or not m.get("title"):
                p.text(x, mid, label("media"), self.color("media"), 8.5, bold=True,
                       valign="middle")
                p.text(x + w, mid, _("Nothing playing"), t.dim, 8, align="right",
                       valign="middle")
                return
            used = self._media_buttons(p, x + w, mid, 12, m)
            p.text(x, mid, join(m["title"], m["artist"]), t.text, 8, valign="middle",
                   max_width=w - used - 6)
            return
        art = 48
        if m and m.get("art") is not None:
            p.pixbuf(m["art"], x, y + 2, art)
        else:
            p.track(x, y + 2, art, art, 6)
            p.note_icon(x + art / 2, y + 2 + art / 2, 28, t.dim)
        tx = x + art + 10
        tw = w - art - 10
        if not m or not m.get("title"):
            p.text(tx, y + 6, label("media"), self.color("media"), 9, bold=True)
            p.text(tx, y + 22, _("Nothing playing"), t.dim, 8)
            return
        p.text(tx, y + 1, m["title"], t.text, 9, bold=True, max_width=tw)
        p.text(tx, y + 16, m["artist"] or m["player"], t.dim, 8, max_width=tw)
        if m.get("length"):
            frac = min(1.0, m["position"] / m["length"])
            p.bar(tx, y + 33, tw, 3, frac, self.color("media"))
            p.text(tx, y + 39, f"{fmt_clock(m['position'])} / {fmt_clock(m['length'])}",
                   t.dim, 6.5)
        self._media_buttons(p, x + w, y + 47, 12, m)

    # ---------------------------------------------------------------- audio

    def _draw_audio(self, p, x, y, w, style):
        t, h = self.t, self.h
        p.text(x, y, label("audio"), self.color("audio"), 9.5, bold=True)
        if h.audio.error:
            p.text(x + w, y + 1, _("unavailable"), t.dim, 8.5, align="right")
        by = y + HEADER_H + 4
        if style == "gauge":
            mw = (w - 8) / 2
            for i, name in enumerate(("L", "R")):
                p.vu_meter(x + i * (mw + 8), by, mw, 56, h.vu[i], h.vu_peak[i], name)
            return
        for i, name in enumerate(("L", "R")):
            yy = by + i * (BAR_H + 4)
            p.text(x, yy + BAR_H / 2, name, t.dim, 7, valign="middle")
            bx, bw = x + 12, w - 12
            p.track(bx, yy, bw, BAR_H, 2)
            level = h.vu[i]
            if level > 0.002:
                p.cr.rectangle(bx, yy, bw * level, BAR_H)
                p.cr.set_source(p.vu_gradient(bx, bw))
                p.cr.fill()
            peak = h.vu_peak[i]
            if peak > 0.01:
                p.cr.rectangle(bx + bw * peak - 1.5, yy, 2, BAR_H)
                p.rgba(t.text, 0.9)
                p.cr.fill()

    # -------------------------------------------------------------- weather

    def _temp(self, c):
        if c is None:
            return "—"
        if self.h.cfg["weather"].get("units") == "imperial":
            c = c * 9 / 5 + 32
        return f"{round(c):.0f}°"

    def _wind(self, kmh):
        if kmh is None:
            return None
        if self.h.cfg["weather"].get("units") == "imperial":
            return f"{kmh / 1.609:.0f} mph"
        return f"{kmh:.0f} km/h"

    def _draw_weather(self, p, x, y, w, style):
        h, t = self.h, self.t
        wx = h.weather
        place = h.cfg["weather"].get("place") or ""
        height = self.block_height(("weather", style))
        if wx is None:
            p.text(x, y + (LINE_H / 2 if style == "bar" else 8), label("weather"),
                   self.color("weather"), 9.5, bold=True,
                   valign="middle" if style == "bar" else "top")
            if h.cfg["weather"].get("lat") is None:
                msg = _("Right-click → Settings… → Weather")
            else:
                msg = h.weather_error or _("updating…")
            p.text(x + w, y + (LINE_H / 2 if style == "bar" else height / 2), msg, t.dim, 7.5,
                   align="right", valign="middle", max_width=w - 70)
            return
        cond_text = _(COND_TEXT.get(wx["cond"], ""))
        today = wx["daily"][0] if wx.get("daily") else {}
        rain = wx.get("rain_soon")
        rain_txt = (_("rain {0}%").format(rain["prob"])
                    if rain and rain["prob"] >= 30 else None)
        if style == "bar":
            mid = y + LINE_H / 2
            p.weather_icon(x + 8, mid, 16, wx["cond"], wx["is_day"])
            tw = p.text(x + 20, mid, self._temp(wx["temp"]), t.text, 9.5, bold=True,
                        valign="middle")
            pw = p.text(x + w, mid, place, t.dim, 7.5, align="right", valign="middle",
                        max_width=w * 0.4)
            p.text(x + 26 + tw, mid, join(cond_text, rain_txt), t.dim, 8, valign="middle",
                   max_width=w - tw - pw - 36)
            return
        p.weather_icon(x + 22, y + CARD_H / 2 - 1, 42, wx["cond"], wx["is_day"])
        tw = p.text(x + 50, y + 2, self._temp(wx["temp"]), t.text, 20, bold=True)
        p.text(x + 50, y + 33, cond_text, t.text, 8, max_width=w - 50)
        right = x + w
        p.text(right, y + 3, place, t.dim, 7.5, align="right", max_width=w - 50 - tw - 10)
        if today:
            p.text(right, y + 16, f"{_('H')} {self._temp(today['hi'])}  "
                                  f"{_('L')} {self._temp(today['lo'])}", t.text, 8,
                   align="right")
        extra = rain_txt or join(
            f"{wx['humidity']:.0f}%" if wx.get("humidity") is not None else None,
            self._wind(wx.get("wind")))
        if extra:
            p.text(right, y + 34, extra, RED if h.alerting("weather") else t.dim, 7.5,
                   align="right")
        if style != "forecast":
            return
        days = [d for d in wx.get("daily", []) if d["date"] > datetime.date.today()][:3]
        fy = y + CARD_H + 10
        p.track(x, fy - 5, w, 1, 0)
        cw = w / max(1, len(days))
        for i, d in enumerate(days):
            cx = x + cw * i + cw / 2
            p.text(cx, fy, _(WEEKDAYS[d["date"].weekday()]), t.dim, 7.5, bold=True,
                   align="center")
            p.weather_icon(cx, fy + 22, 20, d["cond"], True)
            p.text(cx, fy + 34, f"{self._temp(d['hi'])} / {self._temp(d['lo'])}", t.text, 7.5,
                   align="center")

    # ----------------------------------------------------------------- lock

    def _draw_lock(self, p, x, y):
        cr = p.cr
        p.rgba(self.t.dim, 0.8)
        cr.rectangle(x - 3.5, y + 4, 7, 5)
        cr.fill()
        cr.set_line_width(1.2)
        cr.arc(x, y + 4, 2.5, math.pi, 0)
        cr.stroke()
