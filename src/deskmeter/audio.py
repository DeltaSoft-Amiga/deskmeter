"""Audio output level (VU meter) through GStreamer.

Listens to the monitor of the default output, which works with both
PulseAudio and PipeWire (pipewire-pulse). Nothing is recorded or stored:
only peak levels are read.
"""

try:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import GLib, Gst
    Gst.init(None)
    _HAVE_GST = (Gst.ElementFactory.find("pulsesrc") is not None
                 and Gst.ElementFactory.find("level") is not None)
except (ImportError, ValueError):
    _HAVE_GST = False

FLOOR_DB = -60.0
PIPELINE = (
    "pulsesrc device=@DEFAULT_MONITOR@ client-name=DeskMeter "
    "! audioconvert ! audio/x-raw,channels=2 "
    "! level interval=40000000 post-messages=true ! fakesink sync=false"
)


def available():
    return _HAVE_GST


class AudioLevel:
    def __init__(self):
        self.peaks = [0.0, 0.0]  # 0..1 per channel
        self.error = None if _HAVE_GST else "GStreamer pulse/level plugins missing"
        self._pipeline = None
        self._retry_id = 0

    @property
    def running(self):
        return self._pipeline is not None

    def start(self):
        if not _HAVE_GST or self._pipeline is not None:
            return
        try:
            self._pipeline = Gst.parse_launch(PIPELINE)
        except GLib.Error as e:
            self.error = str(e)
            return
        bus = self._pipeline.get_bus()
        bus.add_signal_watch()
        bus.connect("message::element", self._on_element)
        bus.connect("message::error", self._on_error)
        self._pipeline.set_state(Gst.State.PLAYING)
        self.error = None

    def stop(self):
        if self._retry_id:
            GLib.source_remove(self._retry_id)
            self._retry_id = 0
        if self._pipeline is not None:
            self._pipeline.get_bus().remove_signal_watch()
            self._pipeline.set_state(Gst.State.NULL)
            self._pipeline = None
        self.peaks = [0.0, 0.0]

    def _on_element(self, _bus, msg):
        s = msg.get_structure()
        if s is None or s.get_name() != "level":
            return
        peaks = s.get_value("peak") or []
        vals = [min(1.0, max(0.0, (db - FLOOR_DB) / -FLOOR_DB)) for db in peaks]
        if len(vals) == 1:
            vals *= 2
        if len(vals) >= 2:
            self.peaks = vals[:2]

    def _on_error(self, _bus, msg):
        err, _dbg = msg.parse_error()
        self.error = err.message
        self.stop()
        # The sound server may restart (or not be up yet at login): try again.
        self._retry_id = GLib.timeout_add_seconds(5, self._retry)

    def _retry(self):
        self._retry_id = 0
        self.start()
        return False
