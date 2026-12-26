import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import kp_core  # noqa: E402
from generate_sample_data import build  # noqa: E402
from kp_core import (MODELS, advise, backtest, clean_prices, daily_series,  # noqa: E402
                     forecast_all, forecast_best, gold_mandi_comparison, gold_price_analytics,
                     normalize_columns, quality_report, standardize_commodity,
                     standardize_market, template_summary, to_bronze, to_silver_prices)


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


ALL_MODELS = {"naive", "seasonal_naive", "moving_avg_7", "damped_trend", "seasonal_damped",
              "ridge_lag"}


@pytest.fixture
def classic_models(monkeypatch):
    """Evaluate without the ML model, to test selection among the statistical models."""
    monkeypatch.setattr(kp_core, "MODELS",
                        {k: v for k, v in kp_core.MODELS.items() if k != "ridge_lag"})


def test_backtest_handles_short_history():
    scores = backtest(np.linspace(100, 110, 35))
    assert set(scores) == ALL_MODELS


def test_forecast_needs_history():
    with pytest.raises(ValueError):
        forecast_best(pd.Series(np.ones(10), index=pd.date_range("2026-01-01", periods=10)))


def test_trend_model_wins_on_clean_trend(classic_models):
    y = np.linspace(100, 200, 120)
    idx = pd.date_range("2026-01-01", periods=120)
    assert forecast_best(pd.Series(y, index=idx))["model"] == "damped_trend"


def _weekly_series(n=120):
    pattern = np.array([0, 3, 5, 2, -2, -5, -3.0])
    y = 100 + 0.1 * np.arange(n) + pattern[np.arange(n) % 7]
    return y, pattern


def test_seasonal_model_reproduces_weekly_pattern():
    y, pattern = _weekly_series()
    pred = MODELS["seasonal_damped"](y, 7)
    expected = 100 + 0.1 * np.arange(120, 127) + pattern[np.arange(120, 127) % 7]
    assert len(pred) == 7
    assert np.abs(pred - expected).max() < 1.5  # damped trend slightly undershoots the slope
    assert np.abs(pred - MODELS["damped_trend"](y, 7)).max() > 2  # seasonality actually applied


def test_seasonal_model_selected_on_weekly_data(classic_models):
    y, _ = _weekly_series()
    idx = pd.date_range("2026-01-01", periods=len(y))
    res = forecast_best(pd.Series(y, index=idx))
    # on this noise-free weekly series both seasonal models beat the non-seasonal trend model
    assert res["model"] in {"seasonal_naive", "seasonal_damped"}
    assert res["scores"]["seasonal_damped"] < res["scores"]["damped_trend"]


def test_seasonal_model_matches_trend_without_seasonality():
    y = np.linspace(100, 200, 60)
    assert np.allclose(MODELS["seasonal_damped"](y, 7), MODELS["damped_trend"](y, 7))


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


# ----------------------------------------------------------- medallion ---
def _raw(rows):
    return pd.DataFrame(rows, columns=["Arrival_Date", "Market", "Commodity", "Min_Price",
                                       "Max_Price", "Modal_Price"])


def test_standardize_names():
    assert standardize_commodity("SOYBEAN ") == "Soyabean"
    assert standardize_commodity("Arhar (Tur/Red Gram)") == "Tur (Arhar)"
    assert standardize_commodity("Jowar") == "Jowar"  # unknown names are kept
    assert standardize_market("  amaravati ") == "Amravati"
    assert standardize_market("akola   mandi") == "Akola Mandi"


def test_bronze_keeps_raw_and_adds_provenance():
    raw = _raw([["01/01/2026", "Akola", "Cotton", 95, 105, 100]])
    b = to_bronze(raw, "unit-test", ingested_at="2026-01-02", is_synthetic=True)
    assert list(b.columns[:6]) == list(raw.columns)
    assert b.loc[0, "source"] == "unit-test" and bool(b.loc[0, "is_synthetic"])
    assert b.loc[0, "ingested_at"] == pd.Timestamp("2026-01-02")
    with pytest.raises(ValueError):
        to_bronze(raw, "")


def test_silver_standardises_dedups_and_flags():
    raw = _raw([["01/01/2026", "Akola", "Soyabean", 95, 105, 100],
                ["01/01/2026", "akola", "Soybean", 95, 105, 100],   # duplicate after standardising
                ["02/01/2026", "Akola", "Soyabean", 110, 120, 100]])  # min above modal
    silver = to_silver_prices(to_bronze(raw, "unit-test", is_synthetic=True))
    assert len(silver) == 2
    assert set(silver["commodity"]) == {"Soyabean"} and set(silver["market"]) == {"Akola"}
    assert silver["range_ok"].tolist() == [True, False]
    assert silver["is_synthetic"].all() and (silver["source"] == "unit-test").all()
    assert "Soybean" in set(silver["commodity_raw"])


def test_quality_report_counts():
    raw = _raw([["01/01/2026", "Akola", "Cotton", 95, 105, 100],
                ["01/01/2026", "Akola", "Cotton", 95, 105, 100],
                ["04/01/2026", "Akola", "Cotton", 95, 105, 101]])
    b = to_bronze(raw, "unit-test")
    rep = quality_report(b, to_silver_prices(b), today="2026-01-10")
    assert (rep["rows_in"], rep["rows_out"], rep["rows_dropped"]) == (3, 2, 1)
    assert rep["pct_dropped"] == pytest.approx(33.33)
    assert rep["days_stale"] == 6 and rep["last_date"] == pd.Timestamp("2026-01-04")


def _gold_silver():
    rows = [["31/12/2025", "Akola", "Cotton", 95, 105, 100],
            ["25/01/2026", "Akola", "Cotton", 105, 115, 110],
            ["31/01/2026", "Akola", "Cotton", 110, 120, 115],
            ["01/02/2026", "Akola", "Cotton", 115, 125, 120],
            ["01/02/2026", "Amravati", "Cotton", 120, 130, 126]]
    return to_silver_prices(to_bronze(_raw(rows), "unit-test"))


def test_gold_price_analytics_hand_computed():
    g = gold_price_analytics(_gold_silver()).set_index("market")
    a = g.loc["Akola"]
    assert a["last_modal"] == 120 and a["last_min"] == 115 and a["last_max"] == 125
    assert a["day_change"] == 5 and a["day_change_pct"] == pytest.approx(5 / 115 * 100)
    assert a["change_7d_pct"] == pytest.approx((120 / 110 - 1) * 100)   # vs 25 Jan
    assert a["change_30d_pct"] == pytest.approx(20.0)                    # vs 31 Dec
    assert a["min_90d"] == 100 and a["max_90d"] == 120 and a["n_days"] == 4
    one = g.loc["Amravati"]  # single observation: no change can be computed
    assert np.isnan(one["day_change_pct"]) and np.isnan(one["change_7d_pct"])


def test_gold_mandi_comparison_ranks():
    comp = gold_mandi_comparison(gold_price_analytics(_gold_silver()))
    assert comp["market"].tolist() == ["Amravati", "Akola"]
    assert comp["rank"].tolist() == [1, 2]
    assert comp["gap_to_best"].tolist() == [0, -6]


# ------------------------------------------------------- P3: evaluation ---
from kp_core import (INSUFFICIENT_HISTORY_MSG, InsufficientHistoryError,  # noqa: E402
                     assess_history, chronological_split, evaluate_models, history_status,
                     mae_rmse_mape, min_history_points)


def _walk(n, seed=0, start=100.0):
    rng = np.random.default_rng(seed)
    return start + np.cumsum(rng.normal(0, 1, n))


def _series(y):
    return pd.Series(y, index=pd.date_range("2026-01-01", periods=len(y)))


def test_chronological_split_is_ordered_and_non_overlapping():
    val, test = chronological_split(100, 7)
    assert val == [72, 79, 86] and test == 93          # oldest -> newest, newest held out
    assert val == sorted(val) and test > max(val)
    assert test + 7 == 100                              # test window ends at the last observation
    assert all(b - a >= 7 for a, b in zip(val + [test], (val + [test])[1:]))  # no overlap


def test_chronological_split_short_history():
    assert chronological_split(35, 7) == ([], None)     # first cut 28 < 30 training points
    val, test = chronological_split(60, 14)             # only 2 folds fit: no separate holdout
    assert val == [32, 46] and test is None


def test_evaluation_never_uses_future_data(monkeypatch):
    seen = []

    def spy(y, h):
        seen.append(len(y))
        return np.repeat(y[-1], h)

    monkeypatch.setattr(kp_core, "MODELS", {"spy": spy})
    evaluate_models(_walk(100), horizon=7)
    assert sorted(seen) == [72, 79, 86, 93]             # only y[:cut], never the later window


def test_validation_metrics_ignore_the_holdout_window():
    y = _walk(120, seed=1)
    corrupted = y.copy()
    corrupted[-7:] *= 3                                  # change only the held-out test window
    a, b = evaluate_models(y, 7), evaluate_models(corrupted, 7)
    cols = ["val_mae", "val_rmse", "val_mape"]
    pd.testing.assert_frame_equal(a[cols], b[cols])      # selection data is unaffected
    assert (a["test_mae"] != b["test_mae"]).all()        # but the test score reacts


def test_mae_rmse_mape_hand_computed():
    m = mae_rmse_mape([102, 100, 106], [100, 100, 100])
    assert m["mae"] == pytest.approx(8 / 3)
    assert m["rmse"] == pytest.approx(np.sqrt(40 / 3))
    assert m["mape"] == pytest.approx(8 / 3)
    m = mae_rmse_mape([110, 90], [100, 100])
    assert (m["mae"], m["rmse"], m["mape"]) == (10, 10, 10)
    with pytest.raises(ValueError):
        mae_rmse_mape([1, 2], [1])


def test_evaluate_models_schema_and_values():
    y = _walk(120, seed=2)
    ev = evaluate_models(y, 7)
    assert set(ev["model"]) == ALL_MODELS and ev["eligible"].all() and ev["has_holdout"].all()
    assert {"val_mae", "val_rmse", "val_mape", "test_mae", "test_rmse", "test_mape"} <= set(ev)
    assert (ev["val_rmse"] >= ev["val_mae"]).all()       # RMSE >= MAE always
    cuts_val, cut_test = chronological_split(120, 7)
    naive = ev.set_index("model").loc["naive"]
    expected = mae_rmse_mape(np.concatenate([np.repeat(y[c - 1], 7) for c in cuts_val]),
                             np.concatenate([y[c:c + 7] for c in cuts_val]))
    assert naive["val_mae"] == pytest.approx(expected["mae"])
    assert naive["val_rmse"] == pytest.approx(expected["rmse"])


def test_model_that_cannot_train_is_ineligible_not_guessed():
    ev = evaluate_models(np.linspace(100, 160, 60), 14).set_index("model")
    assert not ev.loc["ridge_lag", "eligible"] and np.isnan(ev.loc["ridge_lag", "val_mae"])
    assert ev.loc["naive", "eligible"] and not ev.loc["naive", "has_holdout"]


def test_seasonal_naive_repeats_last_week():
    y = np.arange(1.0, 15.0)
    assert MODELS["seasonal_naive"](y, 9).tolist() == [8, 9, 10, 11, 12, 13, 14, 8, 9]
    with pytest.raises(ValueError):
        MODELS["seasonal_naive"](np.ones(5), 3)


def test_ridge_lag_predicts_finite_and_needs_history():
    y = _walk(120, seed=3)
    pred = MODELS["ridge_lag"](y, 14)
    assert pred.shape == (14,) and np.isfinite(pred).all()
    with pytest.raises(ValueError):
        MODELS["ridge_lag"](y[:50], 7)


# ------------------------------------------------- P3: selection & horizon ---
def test_selection_uses_validation_mae_and_prefers_simpler_on_ties(monkeypatch):
    flat = lambda y, h: np.repeat(y[-1], h)                      # noqa: E731
    same = lambda y, h: np.repeat(y[-1], h)                      # noqa: E731
    bad = lambda y, h: np.repeat(y[-1] * 1.5, h)                 # noqa: E731
    monkeypatch.setattr(kp_core, "MODELS", {"bad": bad, "first": flat, "second": same})
    res = forecast_best(_series(_walk(120)))
    assert res["model"] == "first"                                # tie -> earliest, never "bad"
    ev = res["evaluation"].set_index("model")
    assert res["mae"] == pytest.approx(ev.loc["first", "test_mae"])   # reported on the holdout
    assert res["metric_basis"] == "holdout"


def test_ml_model_selected_only_when_it_wins_validation_mae():
    y = np.linspace(100, 200, 120)                                # noise-free trend
    res = forecast_best(_series(y))
    ev = res["evaluation"].set_index("model")
    assert res["model"] == ev["val_mae"].idxmin() == "ridge_lag"
    assert ev.loc["ridge_lag", "val_mae"] < ev.loc["damped_trend", "val_mae"]


@pytest.mark.parametrize("horizon", [7, 14])
def test_forecast_horizons_and_output_schema(horizon):
    s = _series(_walk(150, seed=4))
    res = forecast_best(s, horizon=horizon)
    fc = res["forecast"]
    assert list(fc.columns) == ["date", "yhat", "lower", "upper"] and len(fc) == horizon
    assert fc["date"].iloc[0] == s.index[-1] + pd.Timedelta(days=1)
    assert (fc["date"].diff().dropna() == pd.Timedelta(days=1)).all()
    assert (fc["lower"] <= fc["yhat"]).all() and (fc["yhat"] <= fc["upper"]).all()
    assert (fc["lower"] >= 0).all() and np.isfinite(fc[["yhat", "lower", "upper"]]).all().all()
    assert res["horizon"] == horizon and res["model_version"] == kp_core.MODEL_VERSION
    assert {"mae", "rmse", "mape", "metric_basis", "scores", "evaluation"} <= set(res)
    assert res["rmse"] >= res["mae"] > 0


def test_band_widens_with_horizon():
    fc = forecast_best(_series(_walk(150, seed=5)), horizon=14)["forecast"]
    width = (fc["upper"] - fc["lower"]).to_numpy()
    assert width[-1] > width[0]


@pytest.mark.parametrize("bad", [0, 15, 7.5, -1, True])
def test_invalid_horizon_rejected(bad):
    with pytest.raises(ValueError):
        forecast_best(_series(_walk(150)), horizon=bad)


def test_default_seven_day_call_still_works(clean):
    fc, scores, facts = forecast_all(clean)                      # no horizon argument
    assert (fc["horizon"] == 7).all() and len(fc) == 7 * len(facts)


def test_forecast_all_output_schema(clean):
    fc, scores, facts = forecast_all(clean, horizon=14)
    assert list(fc.columns) == ["commodity", "market", "date", "yhat", "lower", "upper", "horizon"]
    assert len(fc) == 14 * len(facts)
    assert {"commodity", "market", "last_date", "last_price", "predicted_price", "model", "mape",
            "action", "change_pct", "confidence", "horizon", "mae", "rmse", "metric_basis",
            "n_points", "model_version"} <= set(facts)
    assert {"commodity", "market", "horizon", "model", "mape", "mae", "rmse", "test_mae",
            "test_rmse", "selected", "eligible"} <= set(scores)
    assert set(facts["metric_basis"]) <= {"holdout", "validation"}
    assert scores.groupby(["commodity", "market"])["selected"].sum().eq(1).all()


# ---------------------------------------- P3: insufficient / missing data ---
def _raw_pair(dates, market="Akola", crop="Cotton", base=7000.0):
    n = len(dates)
    return pd.DataFrame({"Arrival_Date": pd.DatetimeIndex(dates).strftime("%d/%m/%Y"),
                         "Market": market, "Commodity": crop,
                         "Modal_Price": base + np.arange(n) % 5})


def _clean_from(dates, **kw):
    return clean_prices(_raw_pair(dates, **kw))


def test_minimum_history_rule():
    assert min_history_points(7) == 60 and min_history_points(14) == 60


def test_forecast_best_refuses_short_history_with_exact_message():
    with pytest.raises(InsufficientHistoryError) as exc:
        forecast_best(_series(_walk(59)))
    assert str(exc.value).startswith("Not enough historical data to generate a reliable forecast.")
    assert isinstance(exc.value, ValueError)                      # old callers keep working
    assert len(forecast_best(_series(_walk(60)))["forecast"]) == 7


def test_assess_history_ok_with_ordinary_gaps():
    days = pd.date_range("2026-01-01", periods=120)
    days = days[days.dayofweek != 6]                              # no Sundays: ~14% missing
    st = assess_history(_clean_from(days), "Cotton", "Akola", 7, as_of="2026-05-01")
    assert st["ok"] and st["code"] == "ok" and st["message"] == ""
    assert 0.8 < st["observed_share"] < 0.9


def test_assess_history_too_short():
    st = assess_history(_clean_from(pd.date_range("2026-01-01", periods=40)), "Cotton", "Akola")
    assert not st["ok"] and st["code"] == "too_short"
    assert st["message"].startswith(INSUFFICIENT_HISTORY_MSG)
    assert st["n_points"] == 40 and st["required_points"] == 60


def test_assess_history_too_many_missing_days():
    days = pd.date_range("2026-01-01", periods=150, freq="3D")    # every 3rd day observed
    st = assess_history(_clean_from(days), "Cotton", "Akola")
    assert not st["ok"] and st["code"] == "too_many_gaps"
    assert st["observed_share"] == pytest.approx(1 / 3, abs=0.02)
    assert "observed price" in st["message"]


def test_assess_history_long_gap_discards_older_history():
    days = list(pd.date_range("2026-01-01", periods=80)) + list(pd.date_range("2026-04-10", periods=30))
    st = assess_history(_clean_from(days), "Cotton", "Akola")
    assert st["history_truncated"] and st["code"] == "too_short" and st["n_points"] == 30
    assert "gap longer than 7 days" in st["message"]


def test_assess_history_stale_and_unknown_pair():
    clean_ = _clean_from(pd.date_range("2026-01-01", periods=120))
    st = assess_history(clean_, "Cotton", "Akola", as_of="2026-06-30")
    assert not st["ok"] and st["code"] == "stale" and "days old" in st["message"]
    assert assess_history(clean_, "Cotton", "Nowhere")["code"] == "no_data"


def test_forecast_all_skips_short_pairs_instead_of_guessing():
    good = _clean_from(pd.date_range("2026-01-01", periods=120), market="Akola")
    short = _clean_from(pd.date_range("2026-04-01", periods=25), market="Washim")
    mixed = pd.concat([good, short], ignore_index=True)
    fc, scores, facts = forecast_all(mixed, horizon=7)
    assert set(facts["market"]) == {"Akola"} and set(fc["market"]) == {"Akola"}
    status = history_status(mixed, 7).set_index("market")
    assert status.loc["Akola", "ok"] and not status.loc["Washim", "ok"]
    assert status.loc["Washim", "code"] == "too_short"
    with pytest.raises(ValueError):
        forecast_all(short, horizon=7)
