"""Weather settings form (a tab of the settings window)."""

import threading

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import weather  # noqa: E402
from . import i18n  # noqa: E402
from .i18n import _  # noqa: E402


class WeatherForm(Gtk.Box):
    def __init__(self, wcfg, on_save):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.set_border_width(16)
        self._on_save = on_save
        self._cfg = dict(wcfg)
        self._places = []

        grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        self.add(grid)
        row = 0

        def label(text):
            lbl = Gtk.Label(label=text, xalign=0)
            return lbl

        # source
        self.provider = Gtk.ComboBoxText()
        for key, name in weather.PROVIDERS.items():
            self.provider.append(key, name)
        self.provider.set_active_id(self._cfg.get("provider") or "open-meteo")
        self.provider.connect("changed", lambda *_: self._update_key_row())
        grid.attach(label(_("Weather source")), 0, row, 1, 1)
        grid.attach(self.provider, 1, row, 2, 1)
        row += 1

        # API key
        self.key_label = label(_("API key"))
        self.key = Gtk.Entry(text=self._cfg.get("api_key") or "", hexpand=True)
        self.key.set_visibility(False)
        self.key.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.key_link = Gtk.LinkButton(uri="https://openweathermap.org",
                                       label=_("Get a free API key"))
        grid.attach(self.key_label, 0, row, 1, 1)
        grid.attach(self.key, 1, row, 1, 1)
        grid.attach(self.key_link, 2, row, 1, 1)
        row += 1

        # location
        self.search = Gtk.SearchEntry(placeholder_text=_("City name"), hexpand=True)
        self.search.set_text(self._cfg.get("place") or "")
        self.search.connect("activate", self._do_search)
        btn = Gtk.Button(label=_("Search"))
        btn.connect("clicked", self._do_search)
        grid.attach(label(_("Location")), 0, row, 1, 1)
        grid.attach(self.search, 1, row, 1, 1)
        grid.attach(btn, 2, row, 1, 1)
        row += 1

        self.results = Gtk.ComboBoxText()
        if self._cfg.get("lat") is not None:
            self.results.append("current", self._cfg.get("place") or
                                f"{self._cfg['lat']:.2f}, {self._cfg['lon']:.2f}")
            self.results.set_active_id("current")
        self.results.connect("changed", self._on_pick)
        grid.attach(self.results, 1, row, 2, 1)
        row += 1

        # units
        self.units = Gtk.ComboBoxText()
        self.units.append("metric", _("Metric (°C, km/h)"))
        self.units.append("imperial", _("Imperial (°F, mph)"))
        self.units.set_active_id(self._cfg.get("units") or "metric")
        grid.attach(label(_("Units")), 0, row, 1, 1)
        grid.attach(self.units, 1, row, 2, 1)
        row += 1

        # refresh
        self.interval = Gtk.SpinButton.new_with_range(10, 180, 5)
        self.interval.set_value(self._cfg.get("interval") or 15)
        grid.attach(label(_("Refresh every (minutes)")), 0, row, 1, 1)
        grid.attach(self.interval, 1, row, 1, 1)
        row += 1

        note = Gtk.Label(xalign=0, wrap=True, max_width_chars=48)
        note.set_markup("<small>%s</small>" % GLib.markup_escape_text(
            _("Your location is sent (rounded to about 1 km) to the source you choose.")))
        note.get_style_context().add_class("dim-label")
        grid.attach(note, 0, row, 3, 1)
        row += 1

        self.status = Gtk.Label(xalign=0)
        grid.attach(self.status, 0, row, 3, 1)
        row += 1

        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        save = Gtk.Button(label=_("Apply"))
        save.get_style_context().add_class("suggested-action")
        save.connect("clicked", self._save)
        buttons.add(save)
        grid.attach(buttons, 0, row, 3, 1)

        self.show_all()
        self.connect("map", lambda *_: self._update_key_row())

    def _update_key_row(self):
        pid = self.provider.get_active_id()
        need = pid in weather.NEEDS_KEY
        for w in (self.key_label, self.key, self.key_link):
            w.set_visible(need)
        if need:
            self.key_link.set_uri(weather.KEY_URL.get(pid, ""))

    def _do_search(self, *_args):
        name = self.search.get_text().strip()
        if not name:
            return
        self.status.set_text(_("Searching…"))

        def work():
            try:
                places, err = weather.search_places(name, i18n.current()), None
            except weather.WeatherError as e:
                places, err = [], str(e)
            GLib.idle_add(self._search_done, places, err)

        threading.Thread(target=work, daemon=True).start()

    def _search_done(self, places, err):
        self._places = places
        self.results.remove_all()
        for i, p in enumerate(places):
            self.results.append(str(i), p["label"])
        if places:
            self.results.set_active(0)
            self.status.set_text("")
        else:
            self.status.set_text(err or _("No places found"))
        return False

    def _on_pick(self, combo):
        pid = combo.get_active_id()
        if pid is None or pid == "current":
            return
        p = self._places[int(pid)]
        self._cfg.update(lat=p["lat"], lon=p["lon"], place=p["name"])

    def _save(self, *_args):
        if self._cfg.get("lat") is None:
            self.status.set_text(_("Choose a location first."))
            return
        pid = self.provider.get_active_id()
        key = self.key.get_text().strip()
        if pid in weather.NEEDS_KEY and not key:
            self.status.set_text(_("This source needs an API key."))
            return
        self._cfg.update(provider=pid, api_key=key, units=self.units.get_active_id(),
                         interval=int(self.interval.get_value()))
        self._on_save(self._cfg)
        self.status.set_text(_("Saved."))
