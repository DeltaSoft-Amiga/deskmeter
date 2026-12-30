"""Settings window. Every change applies at once and is saved."""

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import alerts, config, i18n, sensors, smart, themes  # noqa: E402
from .i18n import _  # noqa: E402
from .render import HEALTH_TEXT, NAMES, STYLE_NAMES, STYLES, TYPES  # noqa: E402
from .weather_form import WeatherForm  # noqa: E402

PAGES = ("widget", "general", "weather", "alerts", "disks")


def _label(text, xalign=0.0, markup=False, dim=False, wrap=False):
    lbl = Gtk.Label(xalign=xalign)
    if markup:
        lbl.set_markup(text)
    else:
        lbl.set_text(text)
    if dim:
        lbl.get_style_context().add_class("dim-label")
    if wrap:
        lbl.set_line_wrap(True)
        lbl.set_max_width_chars(60)
    return lbl


def _heading(text):
    return _label(f"<b>{GLib.markup_escape_text(text)}</b>", markup=True)


def _combo(options, active, on_change):
    """options: [(id, text)]; ids are strings."""
    combo = Gtk.ComboBoxText()
    for key, text in options:
        combo.append(key, text)
    combo.set_active_id(active)
    combo.connect("changed", lambda c: on_change(c.get_active_id()))
    return combo


def _page():
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.set_border_width(16)
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroller.add(box)
    return scroller, box


class SettingsWindow(Gtk.Window):
    def __init__(self, app):
        super().__init__(title=_("DeskMeter settings"))
        self.app = app
        self.cfg = app.cfg
        self.target = None
        self.set_keep_above(True)   # widgets usually sit below other windows
        self.set_default_size(560, 620)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("io.github.DeltaSoft_Amiga.deskmeter")

        self.notebook = Gtk.Notebook()
        self.add(self.notebook)
        self._pages = {}
        self._build_all()

    def _build_all(self):
        for child in self.notebook.get_children():
            self.notebook.remove(child)
        builders = (("widget", _("Widget"), self._build_widget_page),
                    ("general", _("General"), self._build_general_page),
                    ("weather", _("Weather"), self._build_weather_page),
                    ("alerts", _("Alerts"), self._build_alerts_page),
                    ("disks", _("Disks"), self._build_disks_page))
        for key, title, build in builders:
            page = build()
            self._pages[key] = page
            self.notebook.append_page(page, Gtk.Label(label=title))
        self.notebook.show_all()

    def show_for(self, widget, page=None):
        if widget is not self.target:
            self.target = widget
            self._rebuild_widget_page()
        if page in PAGES:
            self.notebook.set_current_page(PAGES.index(page))
        self.show_all()
        self.present()
        for w in widget.windows():
            w.reveal()

    def widgets_changed(self):
        if self.target not in self.app.widgets:
            self.target = self.app.widgets[0]
        self._rebuild_widget_page()

    def _changed(self):
        self.app.changed()

    # ------------------------------------------------------------ widget tab

    def _build_widget_page(self):
        self._widget_scroller, self._widget_box = _page()
        return self._widget_scroller

    def _rebuild_widget_page(self):
        box = self._widget_box
        for child in box.get_children():
            box.remove(child)
        if self.target is None:
            return
        wcfg = self.target.wcfg

        # which widget
        if len(self.app.widgets) > 1:
            row = Gtk.Box(spacing=10)
            row.pack_start(_label(_("Widget")), False, False, 0)
            options = [(str(i), _("Widget {0}").format(i + 1))
                       for i in range(len(self.app.widgets))]
            combo = _combo(options, str(self.app.widgets.index(self.target)),
                           lambda key: self.show_for(self.app.widgets[int(key)]))
            row.pack_start(combo, False, False, 0)
            box.add(row)

        # indicators: order, visibility, style
        box.add(_heading(_("Indicators")))
        box.add(_label(_("Tick what to show, in the order you want it; arrows change the order."), dim=True))
        shown = [dict(i) for i in wcfg["indicators"] if i.get("type") in STYLES]
        rows = shown + [{"type": t, "style": STYLES[t][0], "_off": True} for t in TYPES
                        if not any(i["type"] == t for i in shown)]
        self._ind_rows = rows
        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        listbox.get_style_context().add_class("frame")
        for index, ind in enumerate(rows):
            listbox.add(self._indicator_row(index, ind))
        box.add(listbox)

        # look
        box.add(_heading(_("Look")))
        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        r = 0

        def put(text, w):
            nonlocal r
            grid.attach(_label(text), 0, r, 1, 1)
            grid.attach(w, 1, r, 1, 1)
            w.set_hexpand(True)
            r += 1

        put(_("Theme"), _combo([(k, _(t.name)) for k, t in themes.THEMES.items()],
                               wcfg["theme"], lambda k: self._set_w("theme", k)))
        size = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.25, 2.0, 0.05)
        size.set_value(wcfg["scale"])
        size.set_digits(2)
        size.connect("value-changed", lambda s: self._set_w("scale", round(s.get_value(), 2)))
        put(_("Size"), size)
        opacity = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
        opacity.set_value(wcfg["opacity"] * 100)
        opacity.set_digits(0)
        opacity.connect("value-changed",
                        lambda s: self._set_w("opacity", round(s.get_value() / 100, 2)))
        put(_("Background opacity"), opacity)
        put(_("Layer"), _combo([("below", _("Below windows")), ("normal", _("Normal")),
                                ("above", _("Above windows"))], wcfg["layer"],
                               lambda k: self._set_w("layer", k)))
        lock = Gtk.CheckButton(label=_("Lock position"))
        lock.set_active(wcfg["locked"])
        lock.connect("toggled", lambda b: self._set_w("locked", b.get_active()))
        grid.attach(lock, 1, r, 1, 1)
        box.add(grid)

        # placement: monitors and workspaces
        from .app import monitor_label, monitors
        box.add(_heading(_("Placement")))
        mons = monitors()
        if len(mons) > 1:
            box.add(_label(_("Show this widget on these monitors:"), dim=True))
            shown_on = self.target.current_monitors()
            checks = []
            for name, mon in mons:
                c = Gtk.CheckButton(label=monitor_label(name, mon))
                c.set_active(name in shown_on)
                c.monitor = name
                checks.append(c)
                box.add(c)
            for c in checks:
                c.connect("toggled", lambda b, cs=checks: self._set_monitors(b, cs))
        workspaces = Gtk.CheckButton(label=_("Show on all workspaces"))
        workspaces.set_active(wcfg.get("all_workspaces", True))
        workspaces.connect("toggled",
                           lambda b: self._set_w("all_workspaces", b.get_active()))
        box.add(workspaces)

        buttons = Gtk.Box(spacing=8)
        add = Gtk.Button(label=_("New widget"))
        add.connect("clicked", lambda *_: self.app.add_widget(self.target))
        buttons.add(add)
        remove = Gtk.Button(label=_("Remove this widget"))
        remove.set_sensitive(len(self.app.widgets) > 1)
        remove.connect("clicked", lambda *_: self.app.remove_widget(self.target))
        buttons.add(remove)
        box.add(buttons)
        box.show_all()

    def _indicator_row(self, index, ind):
        kind = ind["type"]
        available = self.app.hub.available(kind)
        row = Gtk.Box(spacing=8)
        row.set_border_width(4)
        check = Gtk.CheckButton()
        check.set_active(not ind.get("_off") and available)
        check.set_sensitive(available)
        check.connect("toggled", lambda b: self._ind_toggle(index, b.get_active()))
        row.pack_start(check, False, False, 0)
        name = _(NAMES[kind])
        if not available:
            name += "  " + _("(not on this computer)")
        lbl = _label(name, dim=not available)
        row.pack_start(lbl, True, True, 0)
        if len(STYLES[kind]) > 1:
            combo = _combo([(s, _(STYLE_NAMES[s])) for s in STYLES[kind]],
                           ind.get("style") if ind.get("style") in STYLES[kind]
                           else STYLES[kind][0],
                           lambda s: self._ind_style(index, s))
            combo.set_sensitive(available)
            combo.set_size_request(130, -1)
            row.pack_start(combo, False, False, 0)
        else:
            row.pack_start(Gtk.Box(width_request=130), False, False, 0)
        for icon, delta in (("go-up-symbolic", -1), ("go-down-symbolic", 1)):
            btn = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            target = index + delta
            btn.set_sensitive(0 <= target < len(self._ind_rows))
            btn.connect("clicked", lambda *_a, d=delta: self._ind_move(index, d))
            row.pack_start(btn, False, False, 0)
        return row

    def _ind_commit(self):
        self.target.wcfg["indicators"] = [
            {"type": i["type"], "style": i["style"]} for i in self._ind_rows if not i.get("_off")]
        self._changed()

    def _ind_toggle(self, index, on):
        # A ticked indicator goes after the ones already shown, so the widget
        # shows them in the order they were ticked; an unticked one goes to
        # the top of the hidden ones.
        rows = self._ind_rows
        ind = rows.pop(index)
        if on:
            ind.pop("_off", None)
        else:
            ind["_off"] = True
        rows.insert(max((k + 1 for k, i in enumerate(rows) if not i.get("_off")), default=0),
                    ind)
        self._ind_commit()
        # Rebuilding the list here would destroy the check button inside its
        # own signal handler; do it once the handler has returned.
        GLib.idle_add(lambda: self._refresh_indicator_list() and False)
        if on and ind["type"] == "weather" and self.cfg["weather"].get("lat") is None:
            self.notebook.set_current_page(PAGES.index("weather"))

    def _ind_style(self, index, style):
        self._ind_rows[index]["style"] = style
        self._ind_commit()

    def _ind_move(self, index, delta):
        rows = self._ind_rows
        target = index + delta
        rows[index], rows[target] = rows[target], rows[index]
        self._ind_commit()
        self._refresh_indicator_list()

    def _refresh_indicator_list(self):
        listbox = next(c for c in self._widget_box.get_children()
                       if isinstance(c, Gtk.ListBox))
        for child in listbox.get_children():
            listbox.remove(child)
        for index, ind in enumerate(self._ind_rows):
            listbox.add(self._indicator_row(index, ind))
        listbox.show_all()

    def _set_monitors(self, button, checks):
        names = [c.monitor for c in checks if c.get_active()]
        if not names:   # at least one monitor: tick it again
            GLib.idle_add(lambda: button.set_active(True) and False)
            return
        # Rebuilding the page from set_monitors would destroy the button in its
        # own signal handler; do it once the handler has returned.
        GLib.idle_add(lambda: self.app.set_monitors(self.target, names) and False)

    def _set_w(self, key, value):
        self.target.wcfg[key] = value
        self._changed()

    # ----------------------------------------------------------- general tab

    def _build_general_page(self):
        scroller, box = _page()
        cfg = self.cfg
        grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        r = 0

        def put(text, w):
            nonlocal r
            grid.attach(_label(text), 0, r, 1, 1)
            grid.attach(w, 1, r, 1, 1)
            w.set_hexpand(True)
            r += 1

        put(_("Language"), _combo(list(i18n.LANGUAGES.items()), cfg.get("language", "en"),
                                  self._set_language))
        put(_("Update interval"),
            _combo([(str(v), f"{v:g} s") for v in (0.5, 1.0, 2.0, 5.0)],
                   str(float(cfg["interval"])), lambda v: self._set_g("interval", float(v))))
        hub = self.app.hub
        if hub.has_battery:
            put(_("Battery update"),
                _combo([("0", _("Same as the others")), ("10", "10 s"), ("30", "30 s"),
                        ("60", "1 min")], str(cfg["battery_interval"]),
                       lambda v: self._set_g("battery_interval", int(v))))
        if hub.gpus:
            options = [("auto", _("Automatic"))] + [(g.id, f"{g.vendor} {g.name}")
                                                     for g in hub.gpus]
            put(_("Graphics card"),
                _combo(options, cfg["gpu"] or "auto",
                       lambda v: (hub.set_gpu(None if v == "auto" else v), self.app.save())))
        box.add(grid)

        clock = Gtk.CheckButton(label=_("24-hour clock"))
        clock.set_active(cfg.get("clock_24h", True))
        clock.connect("toggled", lambda b: self._set_g("clock_24h", b.get_active()))
        box.add(clock)
        login = Gtk.CheckButton(label=_("Start at login"))
        login.set_active(config.autostart_enabled())
        login.connect("toggled", lambda b: config.set_autostart(b.get_active()))
        box.add(login)
        if hub.gpu is not None and getattr(hub.gpu, "needs_permission", False):
            box.add(_label(_("Intel GPU usage needs permission (see README)"), dim=True,
                           wrap=True))
        return scroller

    def _set_g(self, key, value):
        self.cfg[key] = value
        self._changed()

    def _set_language(self, code):
        self.cfg["language"] = code
        i18n.set_language(code)
        self._changed()
        # Rebuild this window in the new language.
        page = self.notebook.get_current_page()
        self.set_title(_("DeskMeter settings"))
        self._build_all()
        self._rebuild_widget_page()
        self.notebook.set_current_page(page)

    # ----------------------------------------------------------- weather tab

    def _build_weather_page(self):
        def saved(wcfg):
            self.cfg["weather"].update(wcfg)
            if self.target is not None and not any(
                    i["type"] == "weather" for i in self.target.wcfg["indicators"]):
                self.target.wcfg["indicators"].insert(0, {"type": "weather", "style": "card"})
                self._rebuild_widget_page()
            self._changed()
            self.app.hub.weather_changed()

        return WeatherForm(self.cfg["weather"], saved)

    # ------------------------------------------------------------ alerts tab

    def _build_alerts_page(self):
        scroller, box = _page()
        acfg = self.cfg["alerts"]
        master = Gtk.CheckButton(label=_("Show desktop notifications"))
        master.set_active(acfg.get("enabled", True))
        box.add(master)
        box.add(_label(_("The indicator concerned also turns red on the widget while an "
                         "alert is active."), dim=True, wrap=True))
        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        rules = (
            ("cpu_temp", _("CPU temperature above"), "°C", 40, 110),
            ("gpu_temp", _("GPU temperature above"), "°C", 40, 110),
            ("ram", _("Memory use above"), "%", 50, 99),
            ("disk", _("A disk fuller than"), "%", 50, 99),
            ("battery", _("Battery below"), "%", 5, 50),
            ("smart", _("Disk health (SMART) problems"), None, 0, 0),
            ("rain", _("Rain chance in the next 3 hours above"), "%", 10, 100),
        )
        for r, (key, text, unit, lo, hi) in enumerate(rules):
            rc = acfg.setdefault(key, {"on": False})
            check = Gtk.CheckButton(label=text)
            check.set_active(rc.get("on", False))
            check.connect("toggled", lambda b, k=key: self._set_alert(k, "on", b.get_active()))
            grid.attach(check, 0, r, 1, 1)
            if unit:
                spin = Gtk.SpinButton.new_with_range(lo, hi, 1)
                spin.set_value(rc.get("limit", lo))
                spin.connect("value-changed",
                             lambda s, k=key: self._set_alert(k, "limit", int(s.get_value())))
                grid.attach(spin, 1, r, 1, 1)
                grid.attach(_label(unit), 2, r, 1, 1)
        master.connect("toggled", lambda b: (acfg.update(enabled=b.get_active()),
                                             grid.set_sensitive(b.get_active()),
                                             self._changed()))
        grid.set_sensitive(acfg.get("enabled", True))
        box.add(grid)
        if self.cfg["weather"].get("lat") is None:
            box.add(_label(_("The rain alert needs a weather location (Weather tab)."),
                           dim=True, wrap=True))
        test = Gtk.Button(label=_("Send a test notification"))
        test.set_halign(Gtk.Align.START)
        test.connect("clicked", lambda *_args: alerts.notify(
            "DeskMeter", _("Notifications work.")))
        box.add(test)
        return scroller

    def _set_alert(self, key, field, value):
        self.cfg["alerts"].setdefault(key, {})[field] = value
        self._changed()

    # ------------------------------------------------------------- disks tab

    def _build_disks_page(self):
        scroller, box = _page()
        self._disks_box = box
        self._fill_disks_page()
        return scroller

    def _fill_disks_page(self):
        box = self._disks_box
        for child in box.get_children():
            box.remove(child)
        dcfg = self.cfg["disks"]
        box.add(_heading(_("Filesystems")))
        auto = Gtk.CheckButton(label=_("Show every disk automatically"))
        auto.set_active(dcfg.get("mounts") is None)
        box.add(auto)
        mounts = sensors.list_mounts()
        checks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        checks.set_margin_start(24)
        chosen = dcfg.get("mounts") or [m for m, _d, _f in mounts]
        for mp, dev, fs in mounts:
            c = Gtk.CheckButton(label=f"{mp}   ({dev}, {fs})")
            c.set_active(mp in chosen)
            c.connect("toggled", lambda *_: self._set_mounts(auto, checks))
            c.mount = mp
            checks.add(c)
        checks.set_sensitive(not auto.get_active())
        auto.connect("toggled", lambda *_: (checks.set_sensitive(not auto.get_active()),
                                            self._set_mounts(auto, checks)))
        box.add(checks)

        box.add(_heading(_("Disk health (SMART)")))
        box.add(_label(_("Read through udisks2: no administrator rights needed. A short "
                         "self-test takes about two minutes and asks for your password."),
                       dim=True, wrap=True))
        hub = self.app.hub
        drives = hub.smart
        if drives is None:
            box.add(_label(hub.smart_error or _("reading…"), dim=True))
        for d in drives or []:
            frame = Gtk.Frame()
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            inner.set_border_width(10)
            title = (f"<b>{GLib.markup_escape_text(d['model'])}</b>  "
                     f"<span foreground='{_health_hex(d['health'])}'><b>"
                     f"{GLib.markup_escape_text(_(HEALTH_TEXT[d['health']]))}</b></span>")
            inner.add(_label(title, markup=True))
            facts = [d.get("device", ""), "NVMe" if d["kind"] == "nvme" else
                     (_("hard disk") if d.get("rotational") else "SATA SSD")]
            if d.get("temp") is not None:
                facts.append(f"{d['temp']:.0f} °C")
            if d.get("hours"):
                facts.append(_("{0} h on").format(f"{d['hours']:,}"))
            if d.get("wear") is not None:
                facts.append(_("{0}% worn").format(d["wear"]))
            if d.get("selftest"):
                facts.append(_("last self-test: {0}").format(d["selftest"]))
            inner.add(_label(" · ".join(f for f in facts if f), dim=True))
            for issue in d["issues"]:
                inner.add(_label("⚠ " + issue))
            btn = Gtk.Button(label=_("Run a short self-test"))
            btn.set_halign(Gtk.Align.START)
            status = _label("", dim=True)
            btn.connect("clicked", lambda b, drive=d, st=status: self._selftest(drive, b, st))
            inner.add(btn)
            inner.add(status)
            frame.add(inner)
            box.add(frame)
        refresh = Gtk.Button(label=_("Read SMART data again"))
        refresh.set_halign(Gtk.Align.START)
        refresh.connect("clicked", lambda *_: self._refresh_smart())
        box.add(refresh)
        box.show_all()

    def _set_mounts(self, auto, checks):
        if auto.get_active():
            self.cfg["disks"]["mounts"] = None
        else:
            self.cfg["disks"]["mounts"] = [c.mount for c in checks.get_children()
                                           if c.get_active()]
        self._changed()

    def _selftest(self, drive, button, status):
        button.set_sensitive(False)
        status.set_text(_("Starting…"))

        def done(err):
            button.set_sensitive(True)
            status.set_text(err or _("Self-test started. Read the result again in a few "
                                     "minutes."))

        smart.start_selftest(drive, done)

    def _refresh_smart(self):
        hub = self.app.hub
        hub.refresh_smart_now()
        GLib.timeout_add(1500, lambda: self._fill_disks_page() and False)


def _health_hex(health):
    return {"ok": "#3fb950", "warning": "#d29922", "failing": "#f85149"}[health]
