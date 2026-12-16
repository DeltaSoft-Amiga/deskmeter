"""Now playing: any MPRIS media player on the session bus.

Covers Spotify, Firefox, Chrome, VLC, Rhythmbox, mpv (with mpv-mpris) and
most other Linux players.
"""

import threading
import urllib.request

import gi
gi.require_version("Gio", "2.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
ART_SIZE = 96


class Media:
    def __init__(self):
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            self._bus = None
        self._current = None          # bus name of the player shown
        self._art = {}                # url -> GdkPixbuf or None (loading/failed)
        self.on_art_loaded = None     # set by the owner to redraw

    def _call(self, name, iface, method, args=None, timeout=400):
        return self._bus.call_sync(name, PATH, iface, method, args, None,
                                   Gio.DBusCallFlags.NO_AUTO_START, timeout, None).unpack()

    def _get_all(self, name):
        return self._call(name, "org.freedesktop.DBus.Properties", "GetAll",
                          GLib.Variant("(s)", (PLAYER,)))[0]

    def _players(self):
        names = self._bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                    "org.freedesktop.DBus", "ListNames", None, None,
                                    Gio.DBusCallFlags.NONE, 400, None).unpack()[0]
        return sorted(n for n in names if n.startswith(PREFIX))

    def read(self):
        """The playing (or most recently shown) player's state, or None."""
        if self._bus is None:
            return None
        try:
            players = self._players()
        except GLib.Error:
            return None
        states = {}
        for name in players:
            try:
                states[name] = self._get_all(name)
            except GLib.Error:
                continue
        if not states:
            self._current = None
            return None
        playing = [n for n, p in states.items() if p.get("PlaybackStatus") == "Playing"]
        if playing:
            self._current = self._current if self._current in playing else playing[0]
        elif self._current not in states:
            self._current = next(iter(states))
        props = states[self._current]
        meta = props.get("Metadata") or {}
        artist = meta.get("xesam:artist") or []
        if isinstance(artist, str):
            artist = [artist]
        length = meta.get("mpris:length") or 0
        art_url = meta.get("mpris:artUrl") or ""
        return {
            "player": self._current[len(PREFIX):].split(".")[0].capitalize(),
            "status": props.get("PlaybackStatus", "Stopped"),
            "title": meta.get("xesam:title") or "",
            "artist": ", ".join(artist),
            "album": meta.get("xesam:album") or "",
            "length": length / 1e6 if length else None,
            "position": (props.get("Position") or 0) / 1e6,
            "can_next": bool(props.get("CanGoNext")),
            "can_prev": bool(props.get("CanGoPrevious")),
            "art": self._art_for(art_url),
        }

    # --------------------------------------------------------------- control

    def command(self, method):
        """method: PlayPause, Next or Previous."""
        if self._bus is None or self._current is None:
            return
        self._bus.call(self._current, PATH, PLAYER, method, None, None,
                       Gio.DBusCallFlags.NO_AUTO_START, 1000, None, None)

    # ------------------------------------------------------------ album art

    def _art_for(self, url):
        if not url:
            return None
        if url in self._art:
            return self._art[url]
        self._art[url] = None
        if len(self._art) > 30:     # keep the cache small
            self._art = {url: None}
        threading.Thread(target=self._load_art, args=(url,), daemon=True).start()
        return None

    def _load_art(self, url):
        pix = None
        try:
            if url.startswith("file://"):
                path = GLib.filename_from_uri(url)[0]
                pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, ART_SIZE, ART_SIZE, True)
            elif url.startswith(("http://", "https://")):
                with urllib.request.urlopen(url, timeout=8) as resp:
                    data = resp.read(4 * 1024 * 1024)
                loader = GdkPixbuf.PixbufLoader()
                loader.write(data)
                loader.close()
                pix = loader.get_pixbuf().scale_simple(ART_SIZE, ART_SIZE,
                                                       GdkPixbuf.InterpType.BILINEAR)
        except (GLib.Error, OSError, ValueError, AttributeError):
            pix = None
        GLib.idle_add(self._art_done, url, pix)

    def _art_done(self, url, pix):
        if url in self._art:
            self._art[url] = pix
            if pix is not None and self.on_art_loaded:
                self.on_art_loaded()
        return False
