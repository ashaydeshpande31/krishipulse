import pandas as pd
import pytest

from kplib import weather

GOOD = {"current": {"time": "2026-12-26T12:00", "temperature_2m": 29.5, "relative_humidity_2m": 41,
                    "precipitation": 0.0, "wind_speed_10m": 8.2},
        "daily": {"time": ["2026-12-26", "2026-12-27"], "temperature_2m_max": [31, 32],
                  "temperature_2m_min": [17, 18], "precipitation_sum": [0, 1.5]}}


def _client(responses, t=None):
    calls = {"n": 0}
    clock = t if t is not None else [1000.0]

    def get(url, params, timeout=8):
        calls["n"] += 1
        r = responses[min(calls["n"] - 1, len(responses) - 1)]
        if isinstance(r, Exception):
            raise r
        return r
    return weather.WeatherClient(get, ttl=100, clock=lambda: clock[0]), calls, clock


def test_parse_valid():
    data, warn = weather.parse_forecast(GOOD)
    assert data["current"]["temperature_c"] == 29.5 and warn == []
    assert len(data["daily"]) == 2


def test_missing_and_out_of_range_fields_become_none_with_warnings():
    bad = {"current": {"time": "t", "temperature_2m": 400, "relative_humidity_2m": None, "precipitation": -1}}
    data, warn = weather.parse_forecast(bad)
    c = data["current"]
    assert c["temperature_c"] is None and c["humidity_pct"] is None and c["rain_mm"] is None and c["wind_kmh"] is None
    assert len(warn) >= 4 and "daily forecast missing" in warn


def test_malformed_payload_raises():
    with pytest.raises(ValueError):
        weather.parse_forecast({"nope": 1})


def test_cache_prevents_second_call_then_expires():
    c, calls, clock = _client([(200, GOOD)])
    assert c.forecast(20.9, 77.7).status == "ok"
    c.forecast(20.9, 77.7)
    assert calls["n"] == 1
    clock[0] += 101
    c.forecast(20.9, 77.7)
    assert calls["n"] == 2


def test_api_failure_without_cache_is_unavailable_not_fabricated():
    c, _, _ = _client([ConnectionError("offline")])
    r = c.forecast(20.9, 77.7)
    assert r.status == "unavailable" and r.data is None and "ConnectionError" in r.error


def test_rate_limit_and_stale_fallback():
    c, _, clock = _client([(200, GOOD), (429, None)])
    assert c.forecast(20.9, 77.7).status == "ok"
    clock[0] += 500
    r = c.forecast(20.9, 77.7)
    assert r.status == "stale" and r.data is not None  # last good copy, clearly marked stale
    c2, _, _ = _client([(429, None)])
    assert c2.forecast(1, 1).status == "rate_limited"


def test_http_error_and_bad_json():
    assert _client([(500, None)])[0].forecast(1, 1).status == "unavailable"
    assert _client([(200, {"x": 1})])[0].forecast(1, 1).status == "unavailable"


def test_history_parse():
    body = {"daily": {"time": ["2026-01-01", "2026-01-02"], "temperature_2m_mean": [20, 21], "precipitation_sum": [0, 3]}}
    c, _, _ = _client([(200, body)])
    r = c.history(20.9, 77.7, "2026-01-01", "2026-01-02")
    assert r.status == "ok" and list(r.data.columns) == ["date", "temp_c", "rain_mm"]
    assert _client([(200, {"daily": {}})])[0].history(1, 1, "a", "b").status == "unavailable"


def test_demo_weather_is_labelled():
    assert weather.demo_weather()["is_demo"] is True


def _weekly_data(n=60):
    idx = pd.date_range("2025-01-01", periods=n * 7)
    price = pd.Series(range(len(idx)), index=idx, dtype=float) + 100
    w = pd.DataFrame({"date": idx, "rain_mm": [(i % 5) for i in range(len(idx))]})
    return price, w


def test_association_refuses_synthetic_prices():
    price, w = _weekly_data()
    r = weather.weather_price_association(price, w, prices_are_synthetic=True)
    assert r["status"] == "synthetic" and r["rho"] is None and "causes" in r["note"]


def test_association_insufficient_and_ok():
    price, w = _weekly_data(10)
    assert weather.weather_price_association(price, w)["status"] == "insufficient"
    price, w = _weekly_data(60)
    r = weather.weather_price_association(price, w)
    assert r["status"] == "ok" and -1 <= r["rho"] <= 1 and "not" in r["note"].lower()
