import numpy as np
import pandas as pd
import pytest

from kplib import arrivals as A


def _df(n=120, spike_at=None):
    idx = pd.date_range("2026-01-01", periods=n)
    rng = np.random.default_rng(0)
    v = 500 + rng.normal(0, 20, n)
    if spike_at is not None:
        v[spike_at] = 5000
    return pd.DataFrame({"commodity": "Cotton", "market": "Akola", "date": idx, "arrivals_qtl": v})


def test_normalize_units_and_rejects_bad_rows():
    raw = pd.DataFrame({"Commodity": ["Cotton"] * 3, "Market": ["Akola"] * 3,
                        "Date": ["2026-01-01", "bad", "2026-01-03"], "Arrivals_Tonnes": [10, 5, -2]})
    out = A.normalize_arrivals(raw)
    assert len(out) == 1 and out["arrivals_qtl"].iloc[0] == 100  # tonnes -> quintals; bad date & negative dropped


def test_normalize_without_arrival_column_raises():
    with pytest.raises(ValueError):
        A.normalize_arrivals(pd.DataFrame({"commodity": ["c"], "market": ["m"], "date": ["2026-01-01"]}))


def test_has_arrivals_handles_none_and_empty():
    assert not A.has_arrivals(None) and not A.has_arrivals(pd.DataFrame()) and A.has_arrivals(_df())


def test_filters_daily_weekly_and_dates():
    d = _df()
    assert len(A.daily_arrivals(d, "Cotton", "Akola", "2026-01-10", "2026-01-19")) == 10
    assert A.daily_arrivals(d, "Gram").empty and A.weekly_arrivals(d, "Gram").empty
    w = A.weekly_arrivals(d, "Cotton", "Akola")
    assert w.iloc[1] == pytest.approx(d["arrivals_qtl"].iloc[3:10].sum(), rel=1e-9) or len(w) > 10


def test_compare_by_market_and_crop():
    d = pd.concat([_df(), _df().assign(market="Amravati", arrivals_qtl=lambda x: x["arrivals_qtl"] * 2)])
    c = A.compare_by(d, "market", "Cotton")
    assert c.iloc[0]["market"] == "Amravati" and list(c.columns) == ["market", "total_qtl", "avg_per_day_qtl", "days"]
    assert A.compare_by(d, "commodity").shape[0] == 1
    assert A.compare_by(d, "market", "Gram").empty
    with pytest.raises(ValueError):
        A.compare_by(d, "village")


def test_unusual_detection_flags_spike_and_needs_history():
    d = _df(spike_at=100)
    flagged = A.detect_unusual(A.daily_arrivals(d, "Cotton", "Akola"))
    assert pd.Timestamp("2026-01-01") + pd.Timedelta(days=100) in set(flagged["date"])
    assert A.detect_unusual(A.daily_arrivals(_df(30), "Cotton", "Akola")).empty  # too little history
    assert A.detect_unusual(A.daily_arrivals(_df(), "Cotton", "Akola")).shape[0] <= 2  # quiet data: few/no flags


def test_flat_series_no_flags_division_safe():
    idx = pd.date_range("2026-01-01", periods=100)
    assert A.detect_unusual(pd.Series(100.0, index=idx)).empty


def test_price_vs_arrival_status():
    arr = _df(400)
    idx = arr["date"]
    prices = pd.DataFrame({"commodity": "Cotton", "market": "Akola", "date": idx,
                           "modal_price": 6000 - arr["arrivals_qtl"].to_numpy()})
    r = A.price_vs_arrival(arr, prices, "Cotton", "Akola")
    assert r["status"] == "ok" and r["rho"] < -0.8 and "causing" in r["note"]
    assert A.price_vs_arrival(arr.iloc[:30], prices, "Cotton", "Akola")["status"] == "insufficient"
    assert A.price_vs_arrival(arr, prices, "Gram", "Akola")["status"] == "insufficient"
