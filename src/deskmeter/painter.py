"""Drawing toolkit: formatting helpers and a Painter bound to a theme."""

import math

import cairo
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

HISTORY = 60
RED = (0.95, 0.30, 0.25)
AMBER = (0.98, 0.75, 0.20)
GREEN = (0.35, 0.85, 0.45)
SUN = (1.0, 0.80, 0.25)


# --------------------------------------------------------------- formatting

def fmt_gib(n):
    return f"{n / 1024 ** 3:.1f}"


def fmt_rate(n):
    for unit, div in (("GB/s", 1e9), ("MB/s", 1e6), ("kB/s", 1e3)):
        if n >= div:
            return f"{n / div:.1f} {unit}" if n < 100 * div else f"{n / div:.0f} {unit}"
    return f"{n:.0f} B/s"


def fmt_rate_short(n):
    for unit, div in (("G", 1e9), ("M", 1e6), ("k", 1e3)):
        if n >= div:
            v = n / div
            return f"{v:.1f}{unit}" if v < 10 else f"{v:.0f}{unit}"
    return f"{n:.0f}"


def log_frac(rate):
    """1 kB/s -> 0, 1 GB/s -> 1, logarithmic in between."""
    return 0.0 if rate < 1e3 else min(1.0, math.log10(rate / 1e3) / 6)


def fmt_size(n):
    """Compact size: 856G, 1.9T, 512M."""
    for unit, div in (("T", 1024 ** 4), ("G", 1024 ** 3), ("M", 1024 ** 2)):
        if n >= div:
            v = n / div
            return f"{v:.1f}{unit}" if v < 10 else f"{v:.0f}{unit}"
    return f"{n / 1024:.0f}K"


def fmt_duration(seconds):
    seconds = int(seconds)
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m:02d}m"
    return f"{m}m"


def fmt_clock(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def mix(a, b, f):
    f = max(0.0, min(1.0, f))
    return tuple(a[i] + (b[i] - a[i]) * f for i in range(3))


def join(*parts):
    return " · ".join(p for p in parts if p)


def rounded_rect(cr, x, y, w, h, r):
    r = max(0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


# ------------------------------------------------------------------ painter

class Painter:
    """Small drawing toolkit bound to one cairo context and one theme."""

    def __init__(self, cr, theme):
        self.cr, self.t = cr, theme

    def rgba(self, color, alpha=1.0):
        if len(color) == 4:
            self.cr.set_source_rgba(color[0], color[1], color[2], color[3] * alpha)
        else:
            self.cr.set_source_rgba(*color, alpha)

    def text(self, x, y, s, color, size=9.0, bold=False, align="left",
             valign="top", max_width=None):
        cr = self.cr
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription.from_string(
            f"{self.t.font} {'Bold ' if bold else ''}{size}"))
        layout.set_text(s, -1)
        if max_width:
            layout.set_width(int(max_width * Pango.SCALE))
            layout.set_ellipsize(Pango.EllipsizeMode.END)
        tw, th = layout.get_pixel_size()
        if align == "right":
            x -= tw
        elif align == "center":
            x -= tw / 2
        if valign == "middle":
            y -= th / 2
        if self.t.shadow:
            cr.move_to(x + 1, y + 1)
            cr.set_source_rgba(0, 0, 0, 0.55)
            PangoCairo.show_layout(cr, layout)
        cr.move_to(x, y)
        self.rgba(color)
        PangoCairo.show_layout(cr, layout)
        return tw

    def stroke(self, color, width, preserve=False):
        cr = self.cr
        if self.t.glow:
            self.rgba(color, 0.22)
            cr.set_line_width(width * 4)
            cr.stroke_preserve()
        self.rgba(color)
        cr.set_line_width(width)
        cr.stroke_preserve() if preserve else cr.stroke()

    def track(self, x, y, w, h, r):
        rounded_rect(self.cr, x, y, w, h, r)
        self.rgba(self.t.track)
        self.cr.fill()

    def bar(self, x, y, w, h, frac, color):
        self.track(x, y, w, h, h / 2)
        frac = max(0.0, min(1.0, frac))
        if frac <= 0:
            return
        if self.t.glow:
            rounded_rect(self.cr, x - 1, y - 1, max(h, w * frac) + 2, h + 2, h / 2 + 1)
            self.rgba(color, 0.25)
            self.cr.fill()
        rounded_rect(self.cr, x, y, max(h, w * frac), h, h / 2)
        self.rgba(color)
        self.cr.fill()

    def graph(self, x, y, w, h, series, vmax, color, fill=True):
        cr = self.cr
        self.track(x, y, w, h, 4)
        values = list(series)
        if len(values) < 2 or vmax <= 0:
            return
        step = w / (HISTORY - 1)
        pts = [(x + w - (len(values) - 1 - i) * step,
                y + h - 1 - (h - 2) * min(1.0, v / vmax)) for i, v in enumerate(values)]
        cr.save()
        rounded_rect(cr, x, y, w, h, 4)
        cr.clip()
        if fill:
            cr.move_to(pts[0][0], y + h)
            for p in pts:
                cr.line_to(*p)
            cr.line_to(pts[-1][0], y + h)
            cr.close_path()
            grad = cairo.LinearGradient(0, y, 0, y + h)
            grad.add_color_stop_rgba(0, *color[:3], self.t.fill_alpha * 1.4)
            grad.add_color_stop_rgba(1, *color[:3], self.t.fill_alpha * 0.3)
            cr.set_source(grad)
            cr.fill()
        cr.move_to(*pts[0])
        for p in pts[1:]:
            cr.line_to(*p)
        self.stroke(color, 1.4)
        cr.restore()

    def ring(self, cx, cy, r, thick, frac, color):
        cr = self.cr
        cr.new_path()
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        self.rgba(self.t.track)
        cr.set_line_width(thick)
        cr.stroke()
        frac = max(0.0, min(1.0, frac))
        if frac > 0.002:
            cr.new_path()
            cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * frac)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            self.stroke(color, thick)
            cr.set_line_cap(cairo.LINE_CAP_BUTT)

    def dial(self, cx, cy, r, needles, color):
        """A 240-degree needle gauge. needles: [(frac, color), ...]."""
        cr = self.cr
        start, sweep = math.radians(150), math.radians(240)

        def ang(f):
            return start + sweep * max(0.0, min(1.0, f))

        # face
        cr.new_path()
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        self.rgba(self.t.track, 0.6)
        cr.fill()
        # scale band and red zone
        band = max(2.5, r * 0.08)
        cr.new_path()
        cr.arc(cx, cy, r - band, start, start + sweep)
        self.rgba(self.t.track, 2.0)
        cr.set_line_width(band)
        cr.stroke()
        cr.new_path()
        cr.arc(cx, cy, r - band, ang(0.85), ang(1.0))
        self.rgba(RED, 0.85)
        cr.set_line_width(band)
        cr.stroke()
        # value arc of the first needle
        f0 = needles[0][0]
        if f0 > 0.002:
            cr.new_path()
            cr.arc(cx, cy, r - band, start, ang(f0))
            self.stroke(color, band)
        # ticks
        for i in range(11):
            a = ang(i / 10)
            major = i % 5 == 0
            r1, r2 = r - band * 2 - (5 if major else 3), r - band * 2 + 1
            cr.move_to(cx + r1 * math.cos(a), cy + r1 * math.sin(a))
            cr.line_to(cx + r2 * math.cos(a), cy + r2 * math.sin(a))
            self.rgba(self.t.dim, 0.9 if major else 0.6)
            cr.set_line_width(1.4 if major else 1)
            cr.stroke()
        # needles
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for frac, ncolor in reversed(needles):
            a = ang(frac)
            ln = r * 0.80
            cr.move_to(cx - r * 0.12 * math.cos(a), cy - r * 0.12 * math.sin(a))
            cr.line_to(cx + ln * math.cos(a), cy + ln * math.sin(a))
            self.stroke(ncolor, max(1.6, r * 0.05))
        cr.set_line_cap(cairo.LINE_CAP_BUTT)
        cr.new_path()
        cr.arc(cx, cy, max(2.5, r * 0.09), 0, 2 * math.pi)
        self.rgba(self.t.text)
        cr.fill()

    def weather_icon(self, cx, cy, size, cond, is_day=True):
        """Vector weather icon centred on (cx, cy), `size` pixels wide."""
        cr, t = self.cr, self.t
        u = size / 24.0  # drawn on a 24x24 grid
        cloud_col = t.text if cond != "storm" else t.dim
        has_cloud = cond != "clear"
        if cond in ("clear", "partly"):
            sx, sy = (cx, cy) if cond == "clear" else (cx - 4 * u, cy - 4 * u)
            r = 5 * u if cond == "clear" else 4.2 * u
            if is_day:
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                for i in range(8):
                    a = i * math.pi / 4
                    cr.move_to(sx + (r + 2 * u) * math.cos(a), sy + (r + 2 * u) * math.sin(a))
                    cr.line_to(sx + (r + 4 * u) * math.cos(a), sy + (r + 4 * u) * math.sin(a))
                self.stroke(SUN, 1.6 * u)
                cr.new_path()
                cr.arc(sx, sy, r, 0, 2 * math.pi)
                self.rgba(SUN)
                cr.fill()
            else:  # crescent moon
                cr.new_path()
                cr.arc(sx, sy, r * 1.15, 0, 2 * math.pi)
                cr.new_sub_path()
                cr.arc_negative(sx + r * 0.7, sy - r * 0.5, r * 1.0, 2 * math.pi, 0)
                cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
                self.rgba((0.85, 0.88, 0.98))
                cr.fill()
                cr.set_fill_rule(cairo.FILL_RULE_WINDING)
        if has_cloud:
            oy = cy + (2 * u if cond == "partly" else -1 * u)
            ox = cx + (2 * u if cond == "partly" else 0)
            cr.new_path()
            cr.arc(ox - 5 * u, oy + 1 * u, 3.6 * u, 0, 2 * math.pi)
            cr.new_sub_path()
            cr.arc(ox, oy - 2 * u, 5 * u, 0, 2 * math.pi)
            cr.new_sub_path()
            cr.arc(ox + 5 * u, oy + 1 * u, 3.6 * u, 0, 2 * math.pi)
            rounded_rect(cr, ox - 8.6 * u, oy + 0.6 * u, 17.2 * u, 4 * u, 2 * u)
            self.rgba(cloud_col, 0.95)
            cr.fill()
            by = oy + 6.2 * u
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            if cond in ("rain", "drizzle"):
                n = 3 if cond == "rain" else 2
                for i in range(n):
                    x0 = ox - 4 * u + i * (8 * u / max(1, n - 1))
                    cr.move_to(x0, by)
                    cr.line_to(x0 - 1.5 * u, by + (5 if cond == "rain" else 3) * u)
                self.stroke((0.45, 0.70, 1.0), 1.5 * u)
            elif cond == "snow":
                for i in range(3):
                    cr.new_path()
                    cr.arc(ox - 4 * u + i * 4 * u, by + (2 if i % 2 else 3.5) * u, 1.1 * u,
                           0, 2 * math.pi)
                    self.rgba((0.90, 0.95, 1.0))
                    cr.fill()
            elif cond == "storm":
                cr.move_to(ox + 1 * u, by - 1 * u)
                cr.line_to(ox - 2 * u, by + 3 * u)
                cr.line_to(ox + 0.5 * u, by + 3 * u)
                cr.line_to(ox - 1.5 * u, by + 7 * u)
                self.stroke(SUN, 1.6 * u)
            elif cond == "fog":
                for i in range(2):
                    cr.move_to(ox - 7 * u, by + i * 2.5 * u)
                    cr.line_to(ox + 7 * u, by + i * 2.5 * u)
                self.stroke(t.dim, 1.4 * u)
            cr.set_line_cap(cairo.LINE_CAP_BUTT)

    def vu_gradient(self, x, w):
        grad = cairo.LinearGradient(x, 0, x + w, 0)
        for stop, color in self.t.vu:
            grad.add_color_stop_rgb(stop, *color)
        return grad

    def vu_meter(self, x, y, w, h, level, peak, name):
        """Analog VU meter with a needle swinging from a pivot below the face."""
        cr = self.cr
        rounded_rect(cr, x, y, w, h, 6)
        self.rgba(self.t.track, 1.3)
        cr.fill()
        cr.save()
        rounded_rect(cr, x, y, w, h, 6)
        cr.clip()
        px, py = x + w / 2, y + h + h * 0.18
        rs = h * 0.98            # scale radius
        half = math.radians(48)

        def ang(f):
            return -math.pi / 2 - half + 2 * half * max(0.0, min(1.0, f))

        def frac(db):
            return (db + 60) / 60

        cr.new_path()
        cr.arc(px, py, rs, ang(0), ang(frac(-6)))
        self.rgba(self.t.dim, 0.8)
        cr.set_line_width(1.5)
        cr.stroke()
        cr.new_path()
        cr.arc(px, py, rs, ang(frac(-6)), ang(1))
        self.rgba(RED, 0.9)
        cr.set_line_width(3)
        cr.stroke()
        for db, text in ((-40, "40"), (-20, "20"), (-10, "10"), (-6, "6"), (-3, "3"),
                         (0, "0")):
            a = ang(frac(db))
            cr.move_to(px + (rs - 4) * math.cos(a), py + (rs - 4) * math.sin(a))
            cr.line_to(px + (rs + 3) * math.cos(a), py + (rs + 3) * math.sin(a))
            self.rgba(RED if db > -6 else self.t.dim)
            cr.set_line_width(1)
            cr.stroke()
            if db in (-40, -20, -10, 0):
                tx, ty = px + (rs + 9) * math.cos(a), py + (rs + 9) * math.sin(a)
                self.text(tx, ty, text, RED if db > -6 else self.t.dim, 5.5,
                          align="center", valign="middle")
        self.text(x + 6, y + h - 13, name, self.t.dim, 7, bold=True)
        # peak lamp
        cr.new_path()
        cr.arc(x + w - 8, y + h - 8, 2.6, 0, 2 * math.pi)
        self.rgba(RED if peak > 0.95 else self.t.track, 1.0 if peak > 0.95 else 2.0)
        cr.fill()
        # needle
        a = ang(level)
        cr.move_to(px, py)
        cr.line_to(px + (rs + 4) * math.cos(a), py + (rs + 4) * math.sin(a))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        self.stroke(self.t.text, 1.4)
        cr.set_line_cap(cairo.LINE_CAP_BUTT)
        cr.restore()

    # ------------------------------------------------------------- extras

    def clock_face(self, cx, cy, r, now, accent):
        """Analog clock with hour, minute and second hands."""
        cr = self.cr
        cr.new_path()
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        self.rgba(self.t.track, 0.8)
        cr.fill()
        cr.new_path()
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        self.rgba(self.t.track, 2.0)
        cr.set_line_width(max(1.5, r * 0.05))
        cr.stroke()
        for i in range(12):
            a = i * math.pi / 6
            major = i % 3 == 0
            r1 = r * (0.78 if major else 0.85)
            cr.move_to(cx + r1 * math.cos(a), cy + r1 * math.sin(a))
            cr.line_to(cx + r * 0.92 * math.cos(a), cy + r * 0.92 * math.sin(a))
            self.rgba(self.t.text if major else self.t.dim)
            cr.set_line_width(max(1.2, r * (0.05 if major else 0.03)))
            cr.stroke()
        sec = now.second + now.microsecond / 1e6
        minute = now.minute + sec / 60
        hour = (now.hour % 12) + minute / 60
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for value, length, width, color in ((hour / 12, 0.50, 0.085, self.t.text),
                                             (minute / 60, 0.74, 0.06, self.t.text),
                                             (sec / 60, 0.82, 0.025, accent)):
            a = value * 2 * math.pi - math.pi / 2
            cr.move_to(cx - r * 0.12 * math.cos(a), cy - r * 0.12 * math.sin(a))
            cr.line_to(cx + r * length * math.cos(a), cy + r * length * math.sin(a))
            self.stroke(color, max(1.0, r * width))
        cr.set_line_cap(cairo.LINE_CAP_BUTT)
        cr.new_path()
        cr.arc(cx, cy, max(2, r * 0.06), 0, 2 * math.pi)
        self.rgba(accent)
        cr.fill()

    def media_icon(self, cx, cy, size, kind, color):
        """kind: play, pause, next, prev."""
        cr = self.cr
        s = size / 2
        self.rgba(color)
        if kind == "play":
            cr.move_to(cx - s * 0.6, cy - s)
            cr.line_to(cx + s * 0.9, cy)
            cr.line_to(cx - s * 0.6, cy + s)
            cr.close_path()
            cr.fill()
        elif kind == "pause":
            cr.rectangle(cx - s * 0.75, cy - s, s * 0.55, 2 * s)
            cr.rectangle(cx + s * 0.2, cy - s, s * 0.55, 2 * s)
            cr.fill()
        else:
            d = 1 if kind == "next" else -1
            for off in (-0.55, 0.25):
                x0 = cx + d * off * s
                cr.move_to(x0 - d * 0.5 * s, cy - s * 0.8)
                cr.line_to(x0 + d * 0.5 * s, cy)
                cr.line_to(x0 - d * 0.5 * s, cy + s * 0.8)
                cr.close_path()
            cr.fill()
            cr.rectangle(cx + d * 0.75 * s - (0 if d > 0 else 0.25 * s), cy - s * 0.8,
                         0.25 * s, 1.6 * s)
            cr.fill()

    def pixbuf(self, pix, x, y, size, radius=4):
        from gi.repository import Gdk
        cr = self.cr
        cr.save()
        rounded_rect(cr, x, y, size, size, radius)
        cr.clip()
        scale = size / max(pix.get_width(), pix.get_height())
        cr.translate(x, y)
        cr.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
        cr.paint()
        cr.restore()

    def note_icon(self, cx, cy, size, color):
        cr = self.cr
        s = size / 24
        self.rgba(color)
        cr.new_path()
        cr.arc(cx - 4 * s, cy + 5 * s, 3 * s, 0, 2 * math.pi)
        cr.fill()
        cr.rectangle(cx - 1.6 * s, cy - 8 * s, 1.6 * s, 13 * s)
        cr.fill()
        cr.move_to(cx - 1.6 * s, cy - 8 * s)
        cr.line_to(cx + 6 * s, cy - 5 * s)
        cr.line_to(cx + 6 * s, cy - 2.5 * s)
        cr.line_to(cx - 1.6 * s, cy - 5.5 * s)
        cr.close_path()
        cr.fill()

    def dot(self, cx, cy, r, color):
        cr = self.cr
        if self.t.glow:
            cr.new_path()
            cr.arc(cx, cy, r * 2, 0, 2 * math.pi)
            self.rgba(color, 0.25)
            cr.fill()
        cr.new_path()
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        self.rgba(color)
        cr.fill()

    def heat(self, frac, base):
        """Colour for a load value: track-ish when idle, base, then red."""
        if frac < 0.6:
            return mix(self.t.dim, base, frac / 0.6)
        return mix(base, RED, (frac - 0.6) / 0.4)
