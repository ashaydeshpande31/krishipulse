import numpy as np
import pandas as pd
import pytest

import kp_core
from kplib import evaluation, scenarios
from kplib.scenarios import Expenses


def _series(n=500, seed=1):
    rng = np.random.default_rng(seed)
    y = 6000 + np.cumsum(rng.normal(0, 20, n))
    return pd.Series(y, index=pd.date_range("2025-01-01", periods=n))


def test_rolling_origin_never_trains_on_future():
    seen = []

    def spy(train, h):
        seen.append(len(train))
        return np.repeat(train[-1], h)

    y = np.arange(1, 201, dtype=float)
    evaluation.rolling_errors(y, spy, horizon=7, min_train=60)
    assert min(seen) == 60 and max(seen) <= 200 - 7  # the last `h` points are only ever test data


def test_evaluate_models_has_mae_rmse_and_baseline():
    s = _series()
    df = evaluation.evaluate_models(s.to_numpy(), kp_core.MODELS, 7)
    assert {"mae", "rmse", "mape", "beats_naive"} <= set(df.columns)
    assert (df["rmse"] >= df["mae"] - 1e-9).all()


def test_band_only_with_enough_samples():
    s = _series(500).to_numpy()
    ok = evaluation.empirical_band(s, kp_core.MODELS["naive"], 14)
    assert ok["supported"] and ok["lo_pct"] < ok["hi_pct"]
    short = evaluation.empirical_band(s[:130], kp_core.MODELS["naive"], 14)
    assert not short["supported"] and "need" in short["reason"]


def test_forecast_points_insufficient_history():
    r = scenarios.forecast_points(_series(40), (7, 14))
    assert r["status"] == "insufficient_data" and r["points"] == {}


def test_forecast_points_full():
    r = scenarios.forecast_points(_series(500), (7, 14))
    assert r["status"] == "ok" and set(r["points"]) == {7, 14}
    p = r["points"][14]
    assert p["lo"] < p["yhat"] < p["hi"] and p["band"]["supported"]
    assert {"mae", "rmse", "mape", "model"} <= set(p)


FC = {"status": "ok", "points": {7: {"yhat": 6100.0, "lo": 6000.0, "hi": 6200.0},
                                  14: {"yhat": 6200.0, "lo": 6000.0, "hi": 6400.0}}}


def test_scenario_numbers():
    df = scenarios.build_scenarios(10, 6000, FC, Expenses(transport_per_quintal=10, other_per_quintal=0, flat_per_sale=0),
                                   sell_pct_today=40, later_horizon=7).set_index("key")
    assert df.loc["today", "gross"] == 60000 and df.loc["today", "expenses"] == 100
    assert df.loc["h7", "gross"] == 61000 and df.loc["h7", "net_low"] == 60000 - 100
    assert df.loc["split", "gross"] == 4 * 6000 + 6 * 6100
    assert df.loc["h14", "diff_vs_today"] == (62000 - 100) - (60000 - 100)
    assert df.loc["h14", "upside_vs_today"] == (64000 - 100) - (60000 - 100)
    assert df.loc["h14", "downside_vs_today"] == (60000 - 100) - (60000 - 100)
    assert bool(df.loc["today", "complete"])


def test_percentage_edges():
    for pct in (0, 100):
        df = scenarios.build_scenarios(10, 6000, FC, Expenses(0, 0, 0), pct, 7).set_index("key")
        assert df.loc["split", "gross"] == pytest.approx(10 * (6000 if pct == 100 else 6100))
    with pytest.raises(ValueError):
        scenarios.build_scenarios(10, 6000, FC, Expenses(), 101)
    with pytest.raises(ValueError):
        scenarios.build_scenarios(0, 6000, FC, Expenses(), 50)


def test_missing_forecast_only_today_available():
    df = scenarios.build_scenarios(10, 6000, {"status": "insufficient_data", "points": {}}, Expenses(0, 0, 0)).set_index("key")
    assert df.loc["today", "status"] == "ok"
    assert (df.loc[["h7", "h14", "split"], "status"] == "forecast_unavailable").all()


def test_unknown_expenses_flagged_not_zero():
    df = scenarios.build_scenarios(10, 6000, FC, Expenses()).set_index("key")
    assert not bool(df.loc["today", "complete"]) and set(df.loc["today", "unknown_costs"]) == {"transport", "other"}


def test_no_band_means_no_range():
    fc = {"status": "ok", "points": {7: {"yhat": 6100.0, "lo": None, "hi": None},
                                      14: {"yhat": 6200.0, "lo": None, "hi": None}}}
    df = scenarios.build_scenarios(10, 6000, fc, Expenses(0, 0, 0)).set_index("key")
    assert pd.isna(df.loc["h7", "net_low"]) and pd.isna(df.loc["h7", "upside_vs_today"])


def test_naive_model_is_not_compared_with_itself():
    import kp_core
    flat = pd.Series(6000.0, index=pd.date_range("2025-01-01", periods=300))
    r = scenarios.forecast_points(flat, (7,))
    assert r["points"][7]["model"] == "naive" and r["points"][7]["beats_naive"] is None
