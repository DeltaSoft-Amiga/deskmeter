"""Desktop widgets: borderless, draggable, lockable windows sharing one Hub."""

import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import config, i18n, themes  # noqa: E402
from .hub import Hub, needs_animation  # noqa: E402
from .i18n import _  # noqa: E402
from .render import NAMES, STYLE_NAMES, STYLES, TYPES, WIDTH, Renderer  # noqa: E402

REVEAL_SECONDS = 4


def monitors():
    """[(name, Gdk.Monitor)] for the connected monitors, in display order."""
    display = Gdk.Display.get_default()
    out = []
    for i in range(display.get_n_monitors()):
        m = display.get_monitor(i)
        out.append((m.get_model() or f"#{i + 1}", m))  # X11: the connector, e.g. DP-1
    return out


def monitor_label(name, monitor):
    g = monitor.get_geometry()
    text = f"{name}  ({monitor.get_manufacturer() or ''} {g.width}×{g.height})".replace(
        "( ", "(")
    if monitor.is_primary():
        text += " · " + _("primary")
    return text


def monitor_at(x, y):
    """Name and geometry of the monitor under a window corner at (x, y)."""
    display = Gdk.Display.get_default()
    m = display.get_monitor_at_point(x + 20, y + 20)
    for name, mon in monitors():
        if mon == m:
            return name, mon.get_geometry()
    name, mon = monitors()[0]
    return name, mon.get_geometry()


class Widget(Gtk.Window):
    def __init__(self, app, wcfg, primary=None, monitor=None):
        super().__init__(title="DeskMeter")
        self.app = app
        # A widget shown on several monitors is one primary window plus copies
        # sharing its settings; each copy belongs to one monitor.
        self.primary = primary or self
        self.copies = []
        self.monitor_key = monitor
        self._user_moved = False
        self.hub = app.hub
        self.wcfg = wcfg
        self.highlight = False
        self._revealing = 0
        self._save_id = 0
        self._menu = None
        self.renderer = Renderer(self)

        self.set_icon_name("io.github.DeltaSoft_Amiga.deskmeter")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        # Not UTILITY: GNOME puts those in the same layer as the application's highest
        # window, so the settings window (kept above) lifted the widget over everything
        self.set_type_hint(Gdk.WindowTypeHint.NORMAL)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)

        self.area = Gtk.DrawingArea()
        self.area.connect("draw", self._on_draw)
        self.add(self.area)
        self.connect("button-press-event", self._on_button)
        self.connect("configure-event", self._on_configure)
        self.connect("realize", lambda *_: self._update_cursor())
        self._restore_position()

    # ------------------------------------------------ state for the renderer

    @property
    def theme(self):
        return themes.get(self.wcfg["theme"])

    @property
    def opacity(self):
        return self.wcfg["opacity"]

    @property
    def composited(self):
        return self.get_screen().is_composited()

    @property
    def locked(self):
        return self.wcfg["locked"]

    def visible_indicators(self):
        out = []
        for ind in self.wcfg["indicators"]:
            kind = ind.get("type")
            if kind not in STYLES or not self.hub.available(kind):
                continue
            style = ind.get("style")
            out.append((kind, style if style in STYLES[kind] else STYLES[kind][0]))
        return out

    def needs_animation(self):
        return needs_animation(self.visible_indicators())

    # ------------------------------------------------------------- position

    def windows(self):
        """The primary window and its copies on other monitors."""
        return [self.primary] + self.primary.copies

    def current_monitors(self):
        """Names of the monitors this widget is shown on."""
        p = self.primary
        if p.monitor_key is not None:
            return [w.monitor_key for w in p.windows()]
        x, y = p.get_position()
        return [monitor_at(x, y)[0]]

    def position_offset(self):
        """[dx, dy] of the primary window from its monitor's corner."""
        x, y = self.wcfg["x"], self.wcfg["y"]
        if x is None or y is None or not self._on_some_monitor(x, y):
            x, y = self._default_position()
        _name, g = monitor_at(x, y)
        return [x - g.x, y - g.y]

    def _place_on_monitor(self):
        """Move to this window's monitor at the shared offset; False if it is gone."""
        mon = dict(monitors()).get(self.monitor_key)
        if mon is None:
            return False
        g = mon.get_geometry()
        dx, dy = self.wcfg.get("offset") or [24, 24]
        width = int(WIDTH * self.wcfg["scale"])
        x = g.x + max(0, min(int(dx), g.width - width))
        y = g.y + max(0, min(int(dy), g.height - 40))
        self.move(x, y)
        if self is self.primary:
            self.wcfg["x"], self.wcfg["y"] = x, y
        return True

    def _restore_position(self):
        if self.monitor_key is not None and self._place_on_monitor():
            return
        x, y = self.wcfg["x"], self.wcfg["y"]
        if x is None or y is None or not self._on_some_monitor(x, y):
            x, y = self._default_position()
        self.move(x, y)

    def _default_position(self):
        """Top-right corner of the primary monitor, inside its free area."""
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        area = monitor.get_workarea()
        index = self.app.cfg["widgets"].index(self.wcfg) if self.wcfg in \
            self.app.cfg["widgets"] else 0
        width = int(WIDTH * self.wcfg["scale"])
        return area.x + area.width - (width + 24) * (index + 1), area.y + 24

    @staticmethod
    def _on_some_monitor(x, y):
        display = Gdk.Display.get_default()
        for i in range(display.get_n_monitors()):
            g = display.get_monitor(i).get_geometry()
            if g.x <= x + 20 < g.x + g.width and g.y <= y + 20 < g.y + g.height:
                return True
        return False

    def reveal(self):
        """Bring the widget in front for a few seconds so it can be found."""
        self._revealing += 1
        self.highlight = True
        self.set_keep_below(False)
        self.set_keep_above(True)
        self.present()
        self.area.queue_draw()
        GLib.timeout_add_seconds(REVEAL_SECONDS, self._end_reveal)

    def _end_reveal(self):
        self._revealing -= 1
        if self._revealing == 0:
            self.highlight = False
            self._apply_layer()
            self.area.queue_draw()
        return False

    def _apply_layer(self):
        if self.wcfg.get("all_workspaces", True):
            self.stick()
        else:
            self.unstick()
        if self._revealing:
            return
        layer = self.wcfg["layer"]
        self.set_keep_above(layer == "above")
        self.set_keep_below(layer == "below")

    def relayout(self):
        """Apply look and size after a settings change."""
        self._apply_layer()
        s = self.wcfg["scale"]
        self.area.set_size_request(int(WIDTH * s), int(self.renderer.height() * s))
        self.resize(1, 1)  # shrink to the new size request
        self._update_cursor()
        self.area.queue_draw()

    def _update_cursor(self):
        win = self.get_window()
        if win is None:
            return
        cursor = None
        if not self.wcfg["locked"]:
            cursor = Gdk.Cursor.new_from_name(win.get_display(), "move")
        win.set_cursor(cursor)

    # --------------------------------------------------------------- drawing

    def _on_draw(self, _widget, cr):
        cr.save()
        cr.set_operator(0)  # CLEAR
        cr.paint()
        cr.restore()
        s = self.wcfg["scale"]
        cr.scale(s, s)
        self.renderer.draw(cr)
        # Content can change height (a disk mounted, SMART loaded...).
        want = int(self.renderer.height() * s)
        if self.area.get_allocated_height() != want:
            GLib.idle_add(self._fix_height)
        return False

    def _fix_height(self):
        self.relayout()
        return False

    # ---------------------------------------------------------------- events

    def _on_button(self, _widget, event):
        if event.type != Gdk.EventType.BUTTON_PRESS:
            return False
        if event.button == 1:
            s = self.wcfg["scale"]
            action = self.renderer.hit(event.x / s, event.y / s)
            if action:
                self.hub.media.command(action)
                GLib.timeout_add(250, lambda: self.hub.tick() and False)
                return True
            if not self.wcfg["locked"]:
                self._user_moved = True
                self.begin_move_drag(event.button, int(event.x_root), int(event.y_root),
                                     event.time)
                return True
        if event.button == 3:
            self._menu = self._build_menu()
            self._menu.popup_at_pointer(event)
            return True
        return False

    def _on_configure(self, *_args):
        if self._save_id:
            GLib.source_remove(self._save_id)
        self._save_id = GLib.timeout_add(600, self._save_position)
        return False

    def _save_position(self):
        self._save_id = 0
        x, y = self.get_position()
        if self.monitor_key is not None:
            # Only a drag by the user moves the widget; the copies follow it to
            # the same spot on their own monitors.
            if self._user_moved:
                self._user_moved = False
                _name, g = monitor_at(x, y)
                self.wcfg["offset"] = [x - g.x, y - g.y]
                for w in self.windows():
                    w._place_on_monitor()
                self.app.save()
            return False
        if self is not self.primary:
            return False
        if (x, y) != (self.wcfg["x"], self.wcfg["y"]):
            self.wcfg["x"], self.wcfg["y"] = x, y
            self.app.save()
        return False

    def flush_position(self):
        if self._save_id:
            GLib.source_remove(self._save_id)
            self._save_position()

    # ------------------------------------------------------------------ menu

    def _changed(self):
        self.app.save()
        self.hub.reconfigure()

    def _toggle_indicator(self, kind, on):
        inds = self.wcfg["indicators"]
        if on and not any(i["type"] == kind for i in inds):
            inds.append({"type": kind, "style": STYLES[kind][0]})
            if kind == "weather" and self.app.cfg["weather"].get("lat") is None:
                self.app.open_settings(self, "weather")
        elif not on:
            self.wcfg["indicators"] = [i for i in inds if i["type"] != kind]
        self._changed()

    def _set_style(self, kind, style):
        for i in self.wcfg["indicators"]:
            if i["type"] == kind:
                i["style"] = style
        self._changed()

    def _toggle_monitor(self, name, on):
        names = [n for n in self.current_monitors() if n != name]
        if on:
            names.append(name)
        if names:
            # This window may be one of those removed: act after the menu closes.
            primary = self.primary
            GLib.idle_add(lambda: self.app.set_monitors(primary, names) and False)

    def _build_menu(self):
        menu = Gtk.Menu()

        def check(parent, label, active, callback):
            item = Gtk.CheckMenuItem(label=label)
            item.set_active(active)
            item.connect("toggled", lambda it: callback(it.get_active()))
            parent.append(item)
            return item

        def radio(parent, label, active, callback):
            item = Gtk.CheckMenuItem(label=label)
            item.set_draw_as_radio(True)
            item.set_active(active)
            item.connect("activate", lambda _it: callback())
            parent.append(item)

        def submenu(parent, label):
            sub = Gtk.Menu()
            item = Gtk.MenuItem(label=label)
            item.set_submenu(sub)
            parent.append(item)
            return sub, item

        def action(parent, label, callback):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda *_: callback())
            parent.append(item)
            return item

        check(menu, _("Lock position"), self.wcfg["locked"],
              lambda on: (self.wcfg.update(locked=on), self._changed()))
        action(menu, _("Settings…"), lambda: self.app.open_settings(self.primary))
        menu.append(Gtk.SeparatorMenuItem())

        shown = {i["type"]: i.get("style") for i in self.wcfg["indicators"]}
        indicators, _i = submenu(menu, _("Indicators"))
        for kind in TYPES:
            sub, item = submenu(indicators, _(NAMES[kind]))
            if not self.hub.available(kind):
                item.set_sensitive(False)
            check(sub, _("Show"), kind in shown,
                  lambda on, k=kind: self._toggle_indicator(k, on))
            if len(STYLES[kind]) > 1:
                sub.append(Gtk.SeparatorMenuItem())
                current = shown.get(kind) or STYLES[kind][0]
                for style in STYLES[kind]:
                    radio(sub, _(STYLE_NAMES[style]), current == style,
                          lambda k=kind, s=style: self._set_style(k, s))

        theme_menu, _t = submenu(menu, _("Theme"))
        for key, theme in themes.THEMES.items():
            radio(theme_menu, _(theme.name), self.wcfg["theme"] == key,
                  lambda k=key: (self.wcfg.update(theme=k), self._changed()))

        mons = monitors()
        if len(mons) > 1:
            mon_menu, _m = submenu(menu, _("Monitors"))
            shown_on = self.current_monitors()
            for name, mon in mons:
                item = check(mon_menu, monitor_label(name, mon), name in shown_on,
                             lambda on, n=name: self._toggle_monitor(n, on))
                if shown_on == [name]:
                    item.set_sensitive(False)  # the last one cannot be unticked
        check(menu, _("Show on all workspaces"), self.wcfg.get("all_workspaces", True),
              lambda on: (self.wcfg.update(all_workspaces=on), self._changed()))

        menu.append(Gtk.SeparatorMenuItem())
        action(menu, _("New widget"), lambda: self.app.add_widget(self.primary))
        remove = action(menu, _("Remove this widget"),
                        lambda: self.app.remove_widget(self.primary))
        remove.set_sensitive(len(self.app.widgets) > 1)
        menu.append(Gtk.SeparatorMenuItem())
        action(menu, _("Quit"), self.app.quit)
        menu.show_all()
        return menu


class DeskMeterApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.DeltaSoft_Amiga.deskmeter")
        self.cfg = config.load()
        i18n.set_language(self.cfg.get("language", "en"))
        self.hub = None
        self.widgets = []      # primary windows, one per widget
        self.settings = None
        self._resync_id = 0

    def save(self):
        config.save(self.cfg)

    def do_activate(self):
        if self.hub is None:
            self.hold()   # widgets are plain windows: keep running while they exist
            self.hub = Hub(self.cfg, self.save)
            for wcfg in self.cfg["widgets"]:
                self._create(wcfg)
            display = Gdk.Display.get_default()
            display.connect("monitor-added", self._monitors_changed)
            display.connect("monitor-removed", self._monitors_changed)
            self.hub.start()
        # On every launch (also a second launch while running) bring the
        # widgets to the front briefly, so the user can always find them.
        for w in self.all_windows():
            w.reveal()

    def all_windows(self):
        return [win for w in self.widgets for win in w.windows()]

    def _create(self, wcfg):
        w = Widget(self, wcfg)
        self.widgets.append(w)
        self.hub.widgets.append(w)
        self._sync_monitors(w)
        w.show_all()
        return w

    def _sync_monitors(self, primary):
        """Give the widget one window on each chosen monitor that is connected."""
        wcfg = primary.wcfg
        connected = [name for name, _m in monitors()]
        chosen = [n for n in (wcfg.get("monitors") or []) if n in connected]
        extra = []
        if chosen:
            if wcfg.get("offset") is None:
                wcfg["offset"] = primary.position_offset()
            # Keep the primary window on the monitor it is on, if chosen.
            here = primary.monitor_key
            if here not in chosen:
                x, y = wcfg["x"], wcfg["y"]
                here = monitor_at(x, y)[0] if x is not None and y is not None else None
            if here in chosen:
                chosen.remove(here)
                chosen.insert(0, here)
            primary.monitor_key, extra = chosen[0], chosen[1:]
        else:
            primary.monitor_key = None
        old = {c.monitor_key: c for c in primary.copies}
        primary.copies = []
        for name in extra:
            copy = old.pop(name, None)
            if copy is None:
                copy = Widget(self, wcfg, primary=primary, monitor=name)
                self.hub.widgets.append(copy)
                copy.show_all()
                copy.relayout()
            primary.copies.append(copy)
        for copy in old.values():
            self._destroy_window(copy)
        for w in primary.windows():
            w._restore_position()

    def _destroy_window(self, win):
        if win in self.hub.widgets:
            self.hub.widgets.remove(win)
        win.destroy()

    def set_monitors(self, primary, names):
        """Settings or menu: show the widget on these monitors."""
        primary.wcfg["monitors"] = list(names) or None
        if not names:
            primary.wcfg["offset"] = None
        self._sync_monitors(primary)
        self.save()
        self.hub.reconfigure()
        for w in primary.windows():
            w.reveal()
        if self.settings is not None:
            self.settings.widgets_changed()

    def _monitors_changed(self, *_args):
        # Monitors come and go in bursts; wait for the layout to settle.
        if self._resync_id:
            GLib.source_remove(self._resync_id)
        self._resync_id = GLib.timeout_add(1000, self._resync_all)

    def _resync_all(self):
        self._resync_id = 0
        for w in self.widgets:
            self._sync_monitors(w)
        self.hub.reconfigure()
        if self.settings is not None:
            self.settings.widgets_changed()
        return False

    def add_widget(self, near=None):
        wcfg = config.new_widget(indicators=[{"type": "clock", "style": "digital"}],
                                 theme=near.wcfg["theme"] if near else "midnight")
        if near is not None:
            x, y = near.get_position()
            width = int(WIDTH * wcfg["scale"])
            wcfg["x"] = x - width - 20 if x - width - 20 > 0 else x + width + 20
            wcfg["y"] = y
        self.cfg["widgets"].append(wcfg)
        w = self._create(wcfg)
        self.save()
        self.hub.reconfigure()
        w.reveal()
        self.open_settings(w, "widget")

    def remove_widget(self, widget):
        if len(self.widgets) <= 1:
            return
        dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.QUESTION,
                                   buttons=Gtk.ButtonsType.OK_CANCEL,
                                   text=_("Remove this widget?"))
        dialog.set_keep_above(True)
        answer = dialog.run()
        dialog.destroy()
        if answer != Gtk.ResponseType.OK:
            return
        self.widgets.remove(widget)
        self.cfg["widgets"].remove(widget.wcfg)
        for win in widget.windows():
            self._destroy_window(win)
        self.save()
        self.hub.reconfigure()
        if self.settings is not None:
            self.settings.widgets_changed()

    def open_settings(self, widget=None, page=None):
        from .settings import SettingsWindow
        if self.settings is None:
            self.settings = SettingsWindow(self)
            self.settings.connect("destroy", lambda *_: setattr(self, "settings", None))
        self.settings.show_for(widget or self.widgets[0], page)

    def changed(self):
        """Settings window: something changed."""
        self.save()
        self.hub.reconfigure()

    def do_shutdown(self):
        for w in self.all_windows():
            w.flush_position()
        if self.hub is not None:
            self.hub.shutdown()
        Gtk.Application.do_shutdown(self)
