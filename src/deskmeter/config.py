"""Settings stored in $XDG_CONFIG_HOME/deskmeter/config.json.

Layout (version 2):
  global settings (language, update interval, GPU, weather, alerts, disks, clock)
  "widgets": a list, one entry per desktop widget, each with its own position,
             look and ordered list of indicators [{"type": ..., "style": ...}].
"""

import copy
import json
import os
import shutil
import sys

APP_ID = "deskmeter"
VERSION = 2

WIDGET_DEFAULTS = {
    "x": None,
    "y": None,
    "locked": False,
    "scale": 1.0,
    "opacity": 0.75,
    "layer": "below",          # below | normal | above
    "theme": "midnight",
    "monitors": None,          # None = where it was put; else monitor names, a copy on each
    "offset": None,            # [dx, dy] from the monitor's corner, when "monitors" is set
    "all_workspaces": True,
    "indicators": [
        {"type": "cpu", "style": "graph"},
        {"type": "gpu", "style": "graph"},
        {"type": "ram", "style": "bar"},
        {"type": "vram", "style": "bar"},
        {"type": "net", "style": "graph"},
        {"type": "audio", "style": "bar"},
    ],
}

DEFAULTS = {
    "version": VERSION,
    "language": "en",          # en | el | system
    "interval": 1.0,           # seconds
    "battery_interval": 0,     # seconds, 0 = at every update
    "gpu": None,               # GPU id, None = automatic
    "clock_24h": True,
    "disks": {"mounts": None},  # None = every real filesystem, else a list
    "weather": {
        "provider": "open-meteo",
        "api_key": "",
        "place": "",
        "lat": None,
        "lon": None,
        "units": "metric",     # metric | imperial
        "interval": 15,        # minutes
    },
    "alerts": {
        "enabled": True,
        "cpu_temp": {"on": True, "limit": 90},
        "gpu_temp": {"on": True, "limit": 85},
        "ram": {"on": True, "limit": 90},
        "disk": {"on": True, "limit": 90},
        "battery": {"on": True, "limit": 15},
        "smart": {"on": True},
        "rain": {"on": False, "limit": 60},
    },
    "widgets": [],
}


def _config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


CONFIG_PATH = os.path.join(_config_home(), APP_ID, "config.json")
AUTOSTART_PATH = os.path.join(_config_home(), "autostart", f"{APP_ID}.desktop")


def new_widget(**overrides):
    w = copy.deepcopy(WIDGET_DEFAULTS)
    w.update(overrides)
    return w


def _merge(base, data):
    """Copy known keys from data into base, recursing into dicts."""
    for key, value in data.items():
        if key not in base:
            continue
        if isinstance(base[key], dict) and isinstance(value, dict):
            _merge(base[key], value)
        else:
            base[key] = value


def _migrate_v1(data):
    """Version 1 had one widget, with 'sections' and 'styles' dicts."""
    w = new_widget()
    for key in ("x", "y", "locked", "scale", "opacity", "layer", "theme"):
        if key in data:
            w[key] = data[key]
    sections, styles = data.get("sections", {}), data.get("styles", {})
    order = ("weather", "cpu", "gpu", "ram", "vram", "net", "audio")
    old_defaults = {"weather": "card", "cpu": "graph", "gpu": "graph", "ram": "bar",
                    "vram": "bar", "net": "graph", "audio": "bar"}
    w["indicators"] = [{"type": t, "style": styles.get(t) or old_defaults[t]} for t in order
                       if sections.get(t, t != "weather")]
    out = {k: v for k, v in data.items() if k in ("interval", "gpu", "weather")}
    out["language"] = "en"
    out["widgets"] = [w]
    return out


def load():
    cfg = copy.deepcopy(DEFAULTS)
    try:
        with open(CONFIG_PATH) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if data and data.get("version", 1) < 2:
        data = _migrate_v1(data)
    widgets = data.pop("widgets", None)
    _merge(cfg, data)
    cfg["version"] = VERSION
    cfg["widgets"] = []
    for w in widgets or [{}]:
        nw = new_widget()
        if isinstance(w, dict):
            _merge(nw, {k: v for k, v in w.items() if k != "indicators"})
            if isinstance(w.get("indicators"), list):
                nw["indicators"] = [dict(i) for i in w["indicators"]
                                    if isinstance(i, dict) and "type" in i]
        cfg["widgets"].append(nw)
    return cfg


def save(cfg):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    # May hold a weather API key: readable by the user only.
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG_PATH)


# ------------------------------------------------------------- autostart

# Inside Flatpak the autostart entry is written by the Background portal on
# the host, where the sandbox cannot see it; remember the choice here.
_PORTAL_MARK = os.path.join(_config_home(), APP_ID, "autostart-portal")


def autostart_enabled():
    from . import host
    if host.IN_FLATPAK:
        return os.path.exists(_PORTAL_MARK)
    return os.path.exists(AUTOSTART_PATH)


def _launch_command():
    exe = shutil.which(APP_ID)
    if exe:
        return exe
    return f"{sys.executable} -m deskmeter"


def set_autostart(enabled):
    from . import host
    if host.IN_FLATPAK:
        reason = "Show the desktop widgets when you log in"
        if host.request_autostart(enabled, reason):
            if enabled:
                os.makedirs(os.path.dirname(_PORTAL_MARK), exist_ok=True)
                open(_PORTAL_MARK, "w").close()
            elif os.path.exists(_PORTAL_MARK):
                os.remove(_PORTAL_MARK)
        return
    if not enabled:
        try:
            os.remove(AUTOSTART_PATH)
        except FileNotFoundError:
            pass
        return
    os.makedirs(os.path.dirname(AUTOSTART_PATH), exist_ok=True)
    with open(AUTOSTART_PATH, "w") as f:
        f.write(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=DeskMeter\n"
            "Comment=System monitor widget for the desktop\n"
            f"Exec={_launch_command()}\n"
            "Icon=io.github.DeltaSoft_Amiga.deskmeter\n"
            "X-GNOME-Autostart-enabled=true\n"
            "X-GNOME-Autostart-Delay=5\n"
        )
