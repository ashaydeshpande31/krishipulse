import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from generate_sample_data import build  # noqa: E402
from kp_core import (advise, backtest, clean_prices, daily_series, forecast_all,  # noqa: E402
                     forecast_best, normalize_columns, template_summary)


@pytest.fixture(scope="module")
def clean():
    return clean_prices(build("2026-12-19", days=400))


def test_normalize_agmarknet_headers():
    df = pd.DataFrame(columns=["Arrival Date", "Min Price (Rs./Quintal)", "Modal Price",
                               "Market Name", "Commodity"])
    cols = set(normalize_columns(df).columns)
    assert {"date", "min_price", "modal_price", "market", "commodity"} <= cols


def test_clean_removes_bad_rows():
    raw = pd.DataFrame({
        "Arrival_Date": ["01/01/2026", "01/01/2026", "02/01/2026", "not a date", "03/01/2026"],
        "Market": ["A"] * 5, "Commodity": ["Cotton"] * 5,
        "Modal_Price": [7000, 7000, -5, 7100, 70000],
    })
    out = clean_prices(raw)
    assert len(out) == 1  # duplicate, negative, bad date and 10x outlier dropped


def test_clean_requires_columns():
    with pytest.raises(ValueError):
        clean_prices(pd.DataFrame({"foo": [1]}))


def test_daily_series_fills_gaps(clean):
    s = daily_series(clean, "Cotton", "Amravati")
    assert s.index.is_monotonic_increasing
    assert (s.index.to_series().diff().dropna() == pd.Timedelta(days=1)).all()


def test_forecast_shape_and_bounds(clean):
    s = daily_series(clean, "Soyabean", "Akola")
    res = forecast_best(s, horizon=7)
    fc = res["forecast"]
    assert len(fc) == 7
    assert (fc["lower"] <= fc["yhat"]).all() and (fc["yhat"] <= fc["upper"]).all()
    assert fc["date"].iloc[0] == s.index[-1] + pd.Timedelta(days=1)
    assert res["model"] in res["scores"]
    assert res["mape"] < 15


def test_backtest_handles_short_history():
    scores = backtest(np.linspace(100, 110, 35))
    assert set(scores) == {"naive", "moving_avg_7", "damped_trend"}


def test_forecast_needs_history():
    with pytest.raises(ValueError):
        forecast_best(pd.Series(np.ones(10), index=pd.date_range("2026-01-01", periods=10)))


def test_trend_model_wins_on_clean_trend():
    y = np.linspace(100, 200, 120)
    idx = pd.date_range("2026-01-01", periods=120)
    assert forecast_best(pd.Series(y, index=idx))["model"] == "damped_trend"


@pytest.mark.parametrize("last,pred,action", [(100, 103, "WAIT"), (100, 97, "SELL_NOW"),
                                              (100, 101, "HOLD")])
def test_advice_thresholds(last, pred, action):
    assert advise(last, pred, 3.0)["action"] == action


def test_confidence_levels():
    assert advise(100, 100, 2)["confidence"] == "high"
    assert advise(100, 100, 6)["confidence"] == "medium"
    assert advise(100, 100, 12)["confidence"] == "low"
    assert advise(100, 100, float("nan"))["confidence"] == "low"


def test_template_summary_has_marathi():
    en, mr = template_summary("Cotton", "Amravati", 7200, 3.2, "WAIT")
    assert "Cotton" in en and "कापूस" not in mr  # commodity name kept in English
    assert "क्विंटल" in mr


def test_forecast_all_pipeline(clean):
    fc, scores, facts = forecast_all(clean, horizon=7)
    assert set(facts["action"]) <= {"WAIT", "SELL_NOW", "HOLD"}
    assert len(fc) == 7 * len(facts)
    assert scores.groupby(["commodity", "market"])["selected"].sum().eq(1).all()
