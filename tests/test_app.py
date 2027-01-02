"""Tests for app/app_logic.py and a headless run of app/app.py (Streamlit AppTest)."""
import importlib
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
sys.path.insert(0, str(APP_DIR))

import app_logic as al  # noqa: E402

EN_MSG = "Not enough historical data to generate a reliable forecast."
MR_MSG = "विश्वासार्ह अंदाज देण्यासाठी पुरेसा जुन्या भावांचा डेटा उपलब्ध नाही."


def _texts():
    """The TEXT dict from app.py without running the Streamlit script."""
    src = (APP_DIR / "app.py").read_text(encoding="utf-8")
    start, end = src.index("TEXT = {"), src.index("\n\n\ndef _sql")
    ns: dict = {}
    exec(src[start:end], ns)  # noqa: S102 - our own file
    return ns["TEXT"]


TEXT = _texts()


# --------------------------------------------------------------------------- app_logic
def _demo():
    return (pd.read_csv(APP_DIR / "demo_forecasts.csv", parse_dates=["date"]),
            pd.read_csv(APP_DIR / "demo_advisories.csv"),
            pd.read_csv(APP_DIR / "demo_model_scores.csv"),
            pd.read_csv(APP_DIR / "demo_status.csv"))


def test_prepare_tables_adds_horizon_to_old_tables():
    fc, adv, _, _ = _demo()
    fc, adv = fc.drop(columns="horizon"), adv.drop(columns="horizon")
    adv = adv[adv["commodity"].notna()].drop_duplicates(["commodity", "market"])
    fc2, adv2, scores2, status2 = al.prepare_tables(fc, adv, None, None)
    assert set(fc2["horizon"]) == {7} and set(adv2["horizon"]) == {7}
    assert scores2.empty and list(scores2.columns) == al.SCORE_COLUMNS
    assert status2["ok"].all() and len(status2) == len(adv2)
    assert al.available_horizons(adv2, status2) == [7]


def test_prepare_tables_keeps_existing_scores_and_status():
    fc, adv, scores, status = _demo()
    out = al.prepare_tables(fc, adv, scores, status)
    assert out[2].equals(scores) and out[3].equals(status)
    assert al.available_horizons(out[1], out[3]) == [7, 14]


def test_export_schema_and_filenames():
    fc, _, _, _ = _demo()
    one = fc[(fc["commodity"] == "Cotton") & (fc["market"] == "Amravati") & (fc["horizon"] == 7)]
    text = al.export_csv(one).decode("utf-8").splitlines()
    assert text[0] == "commodity,market,date,yhat,lower,upper"
    assert len(text) == 8
    assert al.export_filename("Soyabean", "Akola", 7) == "forecast_Soyabean_Akola.csv"
    assert al.export_filename("Soyabean", "Akola", 14) == "forecast_Soyabean_Akola_14d.csv"
    assert al.export_filename("Green Gram", "Akot", 7) == "forecast_Green_Gram_Akot.csv"


@pytest.mark.parametrize("lang", ["English", "मराठी"])
@pytest.mark.parametrize("code", ["no_data", "too_short", "too_many_gaps", "stale"])
def test_insufficient_message_each_code(lang, code):
    t = TEXT[lang]
    row = pd.Series({"code": code, "n_points": 20, "required_points": 60, "observed_share": 0.4,
                     "age_days": 30, "history_truncated": False})
    msg = al.insufficient_message(row, t, 14)
    assert msg.startswith(t["insufficient"])
    assert len(msg) > len(t["insufficient"])
    assert "{" not in msg
    if code == "too_short":
        assert "20" in msg and "60" in msg


def test_insufficient_message_handles_missing_row_and_truncation():
    en = TEXT["English"]
    assert al.insufficient_message(None, en, 7) == f"{EN_MSG} {en['no_forecast']}"
    row = pd.Series({"code": "too_short", "n_points": float("nan"), "history_truncated": True})
    msg = al.insufficient_message(row, en, 7)
    assert en["reason_truncated"] in msg and msg.startswith(EN_MSG)


def test_comparison_table_sorted_and_localised():
    _, _, scores, _ = _demo()
    pair = scores[(scores["commodity"] == "Cotton") & (scores["market"] == "Amravati")
                  & (scores["horizon"] == 7)]
    for lang in TEXT:
        t = TEXT[lang]
        table = al.comparison_table(pair, t)
        assert len(table) == len(pair)
        assert table["MAE"].is_monotonic_increasing
        assert (table[t["chosen"]] == "✓").sum() == 1
        assert set(table[t["model"]]) <= set(t["models"].values())


def test_translations_cover_the_same_keys():
    assert set(TEXT["English"]) == set(TEXT["मराठी"])
    assert set(TEXT["English"]["models"]) == set(TEXT["मराठी"]["models"])
    for key in ("WAIT", "SELL_NOW", "HOLD"):
        assert key in TEXT["English"] and key in TEXT["मराठी"]


# --------------------------------------------------------------------------- headless app
@pytest.fixture
def run_app(monkeypatch):
    """Factory: run app.py headless against a demo dir, with the data cache cleared."""
    at_mod = pytest.importorskip("streamlit.testing.v1")
    import streamlit as st

    def run(demo_dir=None, lang="English", horizon=7):
        monkeypatch.delenv("DATABRICKS_WAREHOUSE_ID", raising=False)
        if demo_dir is not None:
            monkeypatch.setenv("KP_DEMO_DIR", str(demo_dir))
        else:
            monkeypatch.delenv("KP_DEMO_DIR", raising=False)
        st.cache_data.clear()
        at = at_mod.AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=60).run()
        assert not at.exception, at.exception
        if lang != "English":
            at.sidebar.radio[0].set_value(lang).run()
        if horizon != 7:
            at.sidebar.radio[1].set_value(horizon).run()
        assert not at.exception, at.exception
        return at

    return run


def _all_text(at) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption]
    parts += [e.value for e in at.warning] + [e.value for e in at.info]
    return "\n".join(parts)


@pytest.mark.parametrize("lang", ["English", "मराठी"])
@pytest.mark.parametrize("horizon", [7, 14])
def test_app_renders_normal_state(run_app, lang, horizon):
    at = run_app(lang=lang, horizon=horizon)
    t = TEXT[lang]
    assert not at.warning
    assert len(at.get("download_button")) == 1
    assert any(e.label == t["help_title"] for e in at.expander)
    assert any(e.label == t["compare_models"] for e in at.expander)
    labels = [m.label for m in at.metric]
    assert t["pred"].format(h=horizon) in labels and t["mae"] in labels and t["rmse"] in labels
    assert t["disc"] in _all_text(at)


def test_app_without_optional_tables(run_app, tmp_path):
    for name in ("demo_prices.csv", "demo_forecasts.csv", "demo_advisories.csv"):
        shutil.copy(APP_DIR / name, tmp_path / name)
    at = run_app(tmp_path)
    assert len(at.get("download_button")) == 1
    assert not [e for e in at.expander if e.label == TEXT["English"]["compare_models"]]


def _demo_with_short_pair(tmp_path) -> Path:
    """Copy of the demo data where Cotton/Achalpur (7 days) has too little history."""
    for p in APP_DIR.glob("demo_*.csv"):
        shutil.copy(p, tmp_path / p.name)
    for name in ("demo_forecasts.csv", "demo_advisories.csv", "demo_model_scores.csv"):
        df = pd.read_csv(tmp_path / name)
        hit = (df["commodity"] == "Cotton") & (df["market"] == "Achalpur") & (df["horizon"] == 7)
        df[~hit].to_csv(tmp_path / name, index=False)
    st = pd.read_csv(tmp_path / "demo_status.csv")
    hit = (st["commodity"] == "Cotton") & (st["market"] == "Achalpur") & (st["horizon"] == 7)
    st.loc[hit, ["ok", "code", "n_points"]] = [False, "too_short", 20]
    st.to_csv(tmp_path / "demo_status.csv", index=False)
    return tmp_path


@pytest.mark.parametrize("lang,msg", [("English", EN_MSG), ("मराठी", MR_MSG)])
def test_app_insufficient_history_state(run_app, tmp_path, lang, msg):
    at = run_app(_demo_with_short_pair(tmp_path), lang=lang)
    assert len(at.warning) == 1
    assert at.warning[0].value.startswith(msg)
    assert not at.get("download_button")
    assert not [m for m in at.metric if m.label == TEXT[lang]["advice"]]
    assert TEXT[lang]["disc"] in _all_text(at)


def test_app_other_pair_still_works_next_to_short_pair(run_app, tmp_path):
    at = run_app(_demo_with_short_pair(tmp_path))
    at.selectbox[1].set_value("Akola").run()
    assert not at.exception and not at.warning
    assert len(at.get("download_button")) == 1


def test_app_module_imports_cleanly():
    assert importlib.import_module("app_logic") is al


def test_prepare_tables_ignores_model_scores_without_metric_columns():
    """An old Delta model_scores table (no mae/rmse) must not crash the forecast page."""
    import pandas as pd
    from app_logic import SCORE_COLUMNS, comparison_table, prepare_tables
    fc = pd.DataFrame({"commodity": ["Cotton"], "market": ["Akola"]})
    adv = pd.DataFrame({"commodity": ["Cotton"], "market": ["Akola"]})
    old = pd.DataFrame({"commodity": ["Cotton"], "market": ["Akola"], "model": ["naive"], "fold": [1]})
    _, _, scores, _ = prepare_tables(fc, adv, old)
    assert list(scores.columns) == SCORE_COLUMNS and scores.empty
    partial = pd.DataFrame({"model": ["naive"], "mae": [1.0], "rmse": [2.0], "mape": [0.5]})
    t = {"model": "Model", "models": {}, "test_mae": "tm", "test_rmse": "tr", "chosen": "ok"}
    assert len(comparison_table(partial, t)) == 1
