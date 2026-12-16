"""Weather from a source the user picks. All of them return the same shape:

{
  "temp": °C, "feels": °C or None, "humidity": % or None, "wind": km/h or None,
  "cond": one of CONDITIONS, "is_day": bool,
  "daily": [{"date": datetime.date, "cond": ..., "hi": °C, "lo": °C}, ...],  # today first
  "rain_soon": {"prob": %, "hours": hours from now} or None   # next ~3 hours
}

Conversion to °F/mph happens when drawing.
"""

import datetime
import json
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

# MET Norway asks every client to identify itself. Point this at the
# project's homepage once it is published.
HOMEPAGE = "https://github.com/deskmeter/deskmeter"
USER_AGENT = f"DeskMeter/{__version__} (+{HOMEPAGE})"

PROVIDERS = {
    "open-meteo": "Open-Meteo",
    "met-norway": "MET Norway (yr.no)",
    "openweathermap": "OpenWeatherMap",
    "wttr": "wttr.in",
}
NEEDS_KEY = {"openweathermap"}
KEY_URL = {"openweathermap": "https://home.openweathermap.org/users/sign_up"}

CONDITIONS = ("clear", "partly", "cloudy", "fog", "drizzle", "rain", "snow", "storm")
COND_TEXT = {"clear": "Clear", "partly": "Partly cloudy", "cloudy": "Cloudy", "fog": "Fog",
             "drizzle": "Drizzle", "rain": "Rain", "snow": "Snow", "storm": "Thunderstorm"}


class WeatherError(Exception):
    pass


def _get(url, params, headers=None):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise WeatherError("API key rejected") from e
        raise WeatherError(f"HTTP {e.code}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise WeatherError(str(getattr(e, "reason", e))) from e


def _coords(cfg):
    lat, lon = cfg.get("lat"), cfg.get("lon")
    if lat is None or lon is None:
        raise WeatherError("no location")
    # About 1 km is plenty for a forecast and reveals less.
    return round(float(lat), 2), round(float(lon), 2)


# ----------------------------------------------------------- place search

def search_places(name, lang="en"):
    data = _get("https://geocoding-api.open-meteo.com/v1/search",
                {"name": name, "count": 8, "language": lang, "format": "json"})
    places = []
    for r in data.get("results") or []:
        parts = [r.get("name"), r.get("admin1"), r.get("country")]
        label = ", ".join(dict.fromkeys(p for p in parts if p))
        places.append({"label": label, "name": r.get("name"),
                       "lat": r["latitude"], "lon": r["longitude"]})
    return places


# ------------------------------------------------------------- providers

def _rain(probs):
    """probs: rain chance (%) per hour from now. Peak chance and when."""
    probs = [p for p in probs if p is not None]
    if not probs:
        return None
    peak = max(probs)
    return {"prob": int(round(peak)), "hours": probs.index(peak)}


def _wmo(code):
    code = int(code)
    if code <= 1:
        return "clear"
    if code == 2:
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if 51 <= code <= 57:
        return "drizzle"
    if 61 <= code <= 67 or 80 <= code <= 82:
        return "rain"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    return "cloudy"


def _open_meteo(cfg):
    lat, lon = _coords(cfg)
    d = _get("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 4,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "weather_code,wind_speed_10m,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
        "hourly": "precipitation_probability", "forecast_hours": 4,
    })
    c, dl = d["current"], d["daily"]
    hourly = (d.get("hourly") or {}).get("precipitation_probability") or []
    return {
        "temp": c["temperature_2m"], "feels": c.get("apparent_temperature"),
        "humidity": c.get("relative_humidity_2m"), "wind": c.get("wind_speed_10m"),
        "cond": _wmo(c["weather_code"]), "is_day": bool(c.get("is_day", 1)),
        "daily": [{"date": datetime.date.fromisoformat(t), "cond": _wmo(code),
                   "hi": hi, "lo": lo}
                  for t, code, hi, lo in zip(dl["time"], dl["weather_code"],
                                             dl["temperature_2m_max"],
                                             dl["temperature_2m_min"])],
        "rain_soon": _rain(hourly[:4]),
    }


def _met_symbol(sym):
    s = sym or ""
    if "thunder" in s:
        return "storm"
    if "snow" in s or "sleet" in s:
        return "snow"
    if "rain" in s:
        return "drizzle" if s.startswith("light") and "showers" not in s else "rain"
    if "fog" in s:
        return "fog"
    if "partlycloudy" in s or "fair" in s:
        return "partly"
    if "cloudy" in s:
        return "cloudy"
    return "clear"


def _met_norway(cfg):
    lat, lon = _coords(cfg)
    d = _get("https://api.met.no/weatherapi/locationforecast/2.0/compact",
             {"lat": lat, "lon": lon})
    series = d["properties"]["timeseries"]
    first = series[0]["data"]
    det = first["instant"]["details"]
    sym = ((first.get("next_1_hours") or first.get("next_6_hours") or {})
           .get("summary", {}).get("symbol_code", ""))
    days = {}
    for entry in series:
        t = datetime.datetime.fromisoformat(entry["time"].replace("Z", "+00:00")).astimezone()
        temp = entry["data"]["instant"]["details"]["air_temperature"]
        day = days.setdefault(t.date(), {"hi": temp, "lo": temp, "sym": None, "dist": 99})
        day["hi"], day["lo"] = max(day["hi"], temp), min(day["lo"], temp)
        nxt = entry["data"].get("next_6_hours") or entry["data"].get("next_1_hours")
        if nxt and abs(t.hour - 12) < day["dist"]:
            day["sym"], day["dist"] = nxt["summary"]["symbol_code"], abs(t.hour - 12)
    daily = [{"date": k, "cond": _met_symbol(v["sym"]), "hi": v["hi"], "lo": v["lo"]}
             for k, v in sorted(days.items())][:4]
    # The compact forecast has rain amounts, not chances: turn mm/h into a chance.
    probs = []
    for entry in series[:4]:
        mm = ((entry["data"].get("next_1_hours") or {}).get("details") or {}).get(
            "precipitation_amount")
        probs.append(None if mm is None else 90 if mm >= 0.5 else 60 if mm >= 0.1 else 0)
    return {
        "temp": det["air_temperature"], "feels": None,
        "humidity": det.get("relative_humidity"),
        "wind": det["wind_speed"] * 3.6 if det.get("wind_speed") is not None else None,
        "cond": _met_symbol(sym), "is_day": not sym.endswith("_night"),
        "daily": daily,
        "rain_soon": _rain(probs),
    }


def _owm_cond(code):
    code = int(code)
    if code < 300:
        return "storm"
    if code < 400:
        return "drizzle"
    if code < 600:
        return "rain"
    if code < 700:
        return "snow"
    if code < 800:
        return "fog"
    if code == 800:
        return "clear"
    return "partly" if code <= 802 else "cloudy"


def _openweathermap(cfg):
    key = (cfg.get("api_key") or "").strip()
    if not key:
        raise WeatherError("API key missing")
    lat, lon = _coords(cfg)
    params = {"lat": lat, "lon": lon, "appid": key, "units": "metric"}
    cur = _get("https://api.openweathermap.org/data/2.5/weather", params)
    fc = _get("https://api.openweathermap.org/data/2.5/forecast", params)
    tz = datetime.timezone(datetime.timedelta(seconds=fc.get("city", {}).get("timezone", 0)))
    days = {}
    today = datetime.datetime.now(tz).date()
    days[today] = {"hi": cur["main"]["temp_max"], "lo": cur["main"]["temp_min"],
                   "cond": _owm_cond(cur["weather"][0]["id"]), "dist": 99}
    for item in fc["list"]:
        t = datetime.datetime.fromtimestamp(item["dt"], tz)
        day = days.setdefault(t.date(), {"hi": -999, "lo": 999, "cond": "clear", "dist": 99})
        day["hi"] = max(day["hi"], item["main"]["temp_max"])
        day["lo"] = min(day["lo"], item["main"]["temp_min"])
        if abs(t.hour - 12) < day["dist"]:
            day["cond"], day["dist"] = _owm_cond(item["weather"][0]["id"]), abs(t.hour - 12)
    return {
        "temp": cur["main"]["temp"], "feels": cur["main"].get("feels_like"),
        "humidity": cur["main"].get("humidity"),
        "wind": cur.get("wind", {}).get("speed", 0) * 3.6,
        "cond": _owm_cond(cur["weather"][0]["id"]),
        "is_day": not cur["weather"][0].get("icon", "d").endswith("n"),
        "daily": [{"date": k, "cond": v["cond"], "hi": v["hi"], "lo": v["lo"]}
                  for k, v in sorted(days.items())][:4],
        # 3-hour steps: the first step covers hours 0-2 from now.
        "rain_soon": _rain([item.get("pop", 0) * 100 for item in fc["list"][:1]] * 3),
    }


_WWO = {
    "clear": {113},
    "partly": {116},
    "cloudy": {119, 122},
    "fog": {143, 248, 260},
    "drizzle": {176, 263, 266, 281, 284, 293, 296, 353},
    "rain": {299, 302, 305, 308, 311, 314, 356, 359},
    "snow": {179, 182, 185, 227, 230, 317, 320, 323, 326, 329, 332, 335, 338, 350,
             362, 365, 368, 371, 374, 377},
    "storm": {200, 386, 389, 392, 395},
}


def _wwo(code):
    code = int(code)
    for cond, codes in _WWO.items():
        if code in codes:
            return cond
    return "cloudy"


def _wttr(cfg):
    lat, lon = _coords(cfg)
    d = _get(f"https://wttr.in/{lat},{lon}", {"format": "j1"})
    c = d["current_condition"][0]
    days = d.get("weather") or []
    is_day = True
    if days:
        try:
            astro = days[0]["astronomy"][0]
            now = datetime.datetime.now().time()
            rise = datetime.datetime.strptime(astro["sunrise"], "%I:%M %p").time()
            sset = datetime.datetime.strptime(astro["sunset"], "%I:%M %p").time()
            is_day = rise <= now <= sset
        except (KeyError, ValueError, IndexError):
            pass
    probs = []
    if days:
        hour = datetime.datetime.now().hour
        for slot in days[0].get("hourly", []):
            start = int(slot.get("time", "0")) // 100
            if start <= hour + 3 and start + 3 > hour:   # 3-hour slots touching the next 3 h
                probs.append(float(slot.get("chanceofrain", 0)))
    return {
        "rain_soon": _rain(probs),
        "temp": float(c["temp_C"]), "feels": float(c["FeelsLikeC"]),
        "humidity": float(c["humidity"]), "wind": float(c["windspeedKmph"]),
        "cond": _wwo(c["weatherCode"]), "is_day": is_day,
        "daily": [{"date": datetime.date.fromisoformat(w["date"]),
                   "cond": _wwo(w["hourly"][min(4, len(w["hourly"]) - 1)]["weatherCode"]),
                   "hi": float(w["maxtempC"]), "lo": float(w["mintempC"])} for w in days],
    }


_FETCHERS = {"open-meteo": _open_meteo, "met-norway": _met_norway,
             "openweathermap": _openweathermap, "wttr": _wttr}


def fetch(cfg):
    fetcher = _FETCHERS.get(cfg.get("provider"), _open_meteo)
    try:
        return fetcher(cfg)
    except WeatherError:
        raise
    except (KeyError, IndexError, TypeError, ValueError) as e:
        raise WeatherError(f"unexpected answer from source ({e})") from e
