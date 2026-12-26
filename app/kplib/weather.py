"""Weather Intelligence (P6) on the free Open-Meteo API (no API key needed).

Never invents live weather: failures return status 'unavailable' / 'rate_limited' (or 'stale'
cached data). `demo_weather()` is an explicit, labelled sample used only as a visible fallback.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import pandas as pd

from .log import log_event

# Approximate town-centre coordinates (decimal degrees).
LOCATIONS = {"Amravati": (20.93, 77.75), "Achalpur": (21.26, 77.51), "Daryapur": (20.93, 77.33),
             "Akola": (20.71, 77.00), "Yavatmal": (20.39, 78.12), "Washim": (20.11, 77.13)}
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
SOURCE = "Open-Meteo (open-meteo.com)"


@dataclass
class WeatherResult:
    status: str  # ok | stale | unavailable | rate_limited
    data: dict | None = None
    fetched_at: float | None = None
    source: str = SOURCE
    error: str = ""
    warnings: list = field(default_factory=list)


def _default_get(url, params, timeout=8):
    import requests

    r = requests.get(url, params=params, timeout=timeout)
    try:
        body = r.json()
    except ValueError:
        body = None
    return r.status_code, body


def _valid(v, lo, hi):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if lo <= f <= hi else None


def parse_forecast(payload: dict) -> tuple[dict, list]:
    """Validate an Open-Meteo forecast payload. Bad/missing fields become None + a warning."""
    if not isinstance(payload, dict) or not isinstance(payload.get("current"), dict):
        raise ValueError("malformed weather response")
    cur, warn = payload["current"], []
    out = {"time": cur.get("time"),
           "temperature_c": _valid(cur.get("temperature_2m"), -30, 60),
           "humidity_pct": _valid(cur.get("relative_humidity_2m"), 0, 100),
           "rain_mm": _valid(cur.get("precipitation"), 0, 500),
           "wind_kmh": _valid(cur.get("wind_speed_10m"), 0, 300)}
    for k, v in out.items():
        if v is None and k != "time":
            warn.append(f"{k} missing or out of range")
    daily = payload.get("daily") or {}
    days = pd.DataFrame({"date": pd.to_datetime(daily.get("time", []), errors="coerce"),
                         "tmax_c": daily.get("temperature_2m_max", []),
                         "tmin_c": daily.get("temperature_2m_min", []),
                         "rain_mm": daily.get("precipitation_sum", [])}) \
        if daily.get("time") else pd.DataFrame(columns=["date", "tmax_c", "tmin_c", "rain_mm"])
    for c in ("tmax_c", "tmin_c", "rain_mm"):
        days[c] = pd.to_numeric(days[c], errors="coerce")
    days = days.dropna(subset=["date"])
    if len(days) == 0:
        warn.append("daily forecast missing")
    return {"current": out, "daily": days}, warn


class WeatherClient:
    def __init__(self, http_get=None, ttl: int = 1800, clock=time.time):
        self._get, self.ttl, self._clock, self._cache = http_get or _default_get, ttl, clock, {}

    def _fetch(self, key, url, params, parser, ttl):
        now = self._clock()
        hit = self._cache.get(key)
        if hit and now - hit[0] < ttl:
            return WeatherResult("ok", hit[1], hit[0], warnings=hit[2])
        try:
            code, body = self._get(url, params)
            if code == 429:
                raise _RateLimited()
            if code != 200:
                raise RuntimeError(f"HTTP {code}")
            data, warn = parser(body)
        except _RateLimited:
            return self._fail(hit, "rate_limited", "rate limit reached")
        except Exception as e:  # network, JSON, validation
            log_event("weather fetch failed", level=30, error=type(e).__name__)
            return self._fail(hit, "unavailable", f"{type(e).__name__}: {e}")
        self._cache[key] = (now, data, warn)
        return WeatherResult("ok", data, now, warnings=warn)

    @staticmethod
    def _fail(hit, status, err):
        if hit:  # serve the last good copy, clearly marked stale
            return WeatherResult("stale", hit[1], hit[0], error=err, warnings=hit[2])
        return WeatherResult(status, None, None, error=err)

    def forecast(self, lat: float, lon: float) -> WeatherResult:
        params = {"latitude": round(lat, 2), "longitude": round(lon, 2), "timezone": "Asia/Kolkata",
                  "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m",
                  "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum", "forecast_days": 7}
        return self._fetch(("f", params["latitude"], params["longitude"]), FORECAST_URL, params,
                           parse_forecast, self.ttl)

    def history(self, lat: float, lon: float, start: str, end: str) -> WeatherResult:
        params = {"latitude": round(lat, 2), "longitude": round(lon, 2), "start_date": start,
                  "end_date": end, "timezone": "Asia/Kolkata",
                  "daily": "temperature_2m_mean,precipitation_sum"}

        def parse(body):
            d = (body or {}).get("daily") or {}
            if not d.get("time"):
                raise ValueError("no historical weather returned")
            df = pd.DataFrame({"date": pd.to_datetime(d["time"]),
                               "temp_c": pd.to_numeric(d.get("temperature_2m_mean"), errors="coerce"),
                               "rain_mm": pd.to_numeric(d.get("precipitation_sum"), errors="coerce")})
            return df, []
        return self._fetch(("h", params["latitude"], params["longitude"], start, end), ARCHIVE_URL,
                           params, parse, 6 * 3600)


class _RateLimited(Exception):
    pass


def demo_weather() -> dict:
    """Labelled SAMPLE values (not real weather) so the page layout can be shown offline."""
    days = pd.date_range(pd.Timestamp.today().normalize(), periods=7)
    return {"is_demo": True,
            "current": {"time": None, "temperature_c": 28.0, "humidity_pct": 55.0, "rain_mm": 0.0, "wind_kmh": 9.0},
            "daily": pd.DataFrame({"date": days, "tmax_c": [32, 33, 31, 30, 32, 33, 34],
                                   "tmin_c": [18, 19, 19, 18, 18, 19, 20], "rain_mm": [0, 0, 2, 5, 0, 0, 0]})}


def weather_price_association(price_series: pd.Series, weather_daily: pd.DataFrame,
                              prices_are_synthetic: bool = False, min_weeks: int = 26) -> dict:
    """Spearman correlation: weekly rainfall vs next-week % price change. Correlation, NOT causation."""
    note = "This is a statistical association only. It does not show that weather causes price changes."
    if prices_are_synthetic:
        return {"status": "synthetic", "rho": None, "n": 0,
                "note": "Price data is synthetic sample data, so any relation to real weather would be meaningless. " + note}
    if price_series is None or weather_daily is None or len(price_series) == 0 or len(weather_daily) == 0:
        return {"status": "insufficient", "rho": None, "n": 0, "note": "Not enough data. " + note}
    p = price_series.resample("W").mean().pct_change().shift(-1) * 100
    w = weather_daily.set_index("date")["rain_mm"].resample("W").sum()
    j = pd.concat([w, p], axis=1, keys=["rain", "next_chg"]).dropna()
    if len(j) < min_weeks:
        return {"status": "insufficient", "rho": None, "n": len(j),
                "note": f"Only {len(j)} overlapping weeks (need {min_weeks}). " + note}
    rho = float(j["rain"].corr(j["next_chg"], method="spearman"))
    return {"status": "ok", "rho": rho, "n": len(j), "note": note}
