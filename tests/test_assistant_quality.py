import pandas as pd
import pytest

from kplib import quality as Q
from kplib.assistant import Assistant
from kplib.data import Bundle


def _bundle(arrivals=None):
    idx = pd.date_range("2026-12-01", periods=20)
    prices = pd.concat([
        pd.DataFrame({"commodity": "Cotton", "market": "Achalpur", "date": idx, "modal_price": [6000 + i * 10 for i in range(20)]}),
        pd.DataFrame({"commodity": "Cotton", "market": "Akola", "date": idx, "modal_price": [5900.0] * 20})])
    adv = pd.DataFrame({"commodity": ["Cotton"], "market": ["Achalpur"], "last_date": ["2026-12-20"],
                        "last_price": [6190.0], "predicted_price": [6200.0], "model": ["naive"], "mape": [1.2],
                        "action": ["HOLD"], "change_pct": [0.2], "confidence": ["high"],
                        "summary_en": ["Cotton at Achalpur is stable."], "summary_mr": ["अचलपूरमध्ये कापसाचा भाव स्थिर आहे."]})
    return Bundle(prices, pd.DataFrame(), adv, arrivals, "demo", "Demo", "now", True)


def test_price_question_uses_real_data_english_and_marathi():
    a = Assistant(_bundle())
    r = a.answer("What is today's cotton price in Achalpur?")
    assert "₹6,190" in r.text and r.status == "ok" and "2026-12-20" in r.sources[0]
    r2 = a.answer("अचलपूरमध्ये कापसाचा भाव किती?")
    assert "₹6,190" in r2.text and "कापूस" in r2.text  # Marathi question -> Marathi answer


def test_best_mandi_does_not_invent_net_costs():
    r = Assistant(_bundle()).answer("Which mandi has the best price for cotton?")
    assert "Achalpur" in r.text and "transport" in r.text.lower() and r.status == "ok"


def test_week_change_and_forecast_and_marathi_explanation():
    a = Assistant(_bundle())
    assert "+" in a.answer("How has cotton price changed this week in Achalpur?").text
    assert "stable" in a.answer("cotton forecast Achalpur").text
    r = a.answer("Explain the cotton forecast in simple Marathi for Achalpur")
    assert "स्थिर" in r.text


def test_unavailable_data_is_stated_not_invented():
    a = Assistant(_bundle())
    assert a.answer("soybean price in Akola").status == "unavailable"
    assert a.answer("cotton price in Washim").status == "unavailable"
    r = a.answer("How have cotton arrivals changed in Akola?")
    assert r.status == "unavailable" and "not available" in r.text


def test_needs_info_and_unknown_and_profile_defaults():
    a = Assistant(_bundle())
    assert a.answer("price").status == "needs_info"
    assert a.answer("").status == "needs_info"
    assert a.answer("tell me a joke").status == "unknown_intent"
    prof = {"crops": ["Cotton"], "mandis": ["Achalpur"]}
    assert "₹6,190" in a.answer("what is the price today", profile=prof).text


def test_arrivals_answer_with_data():
    idx = pd.date_range("2026-11-01", periods=50)
    arr = pd.DataFrame({"commodity": "Cotton", "market": "Akola", "date": idx, "arrivals_qtl": 100.0})
    r = Assistant(_bundle(arr)).answer("cotton arrivals in Akola")
    assert r.status == "ok" and "quintals" in r.text


def _clean():
    idx = pd.date_range("2026-01-01", periods=10)
    return pd.DataFrame({"commodity": "Cotton", "market": "Akola", "variety": "x", "date": idx,
                         "min_price": 5900.0, "max_price": 6100.0, "modal_price": 6000.0})


def test_quality_passes_on_clean_data_and_detects_problems():
    r = Q.validate_prices(_clean(), ["Cotton"], ["Akola"], ingested_at="2026-12-26")
    assert r.passed and r.counts()["fail"] == 0
    bad = pd.concat([_clean(), _clean().iloc[:2]]).drop(index=[3, 4]).reset_index(drop=True)
    bad.loc[0, "modal_price"] = -5
    bad.loc[1, "min_price"] = 9999
    bad["market"] = bad["market"].replace({"Akola": "Atlantis"}).where(bad.index != 5, "Akola")
    r2 = Q.validate_prices(bad, ["Cotton"], ["Akola"])
    status = {n: s for n, s, _ in r2.checks}
    assert not r2.passed
    assert status["duplicate records"] == "fail" and status["modal price > 0"] == "fail"
    assert status["mandi identifiers"] == "fail" and status["min <= modal <= max"] == "warn"
    assert "|" in r2.to_markdown()


def test_missing_dates_reported():
    d = _clean().drop(index=[4, 5, 6])
    st = {n: (s, det) for n, s, det in Q.validate_prices(d).checks}
    assert st["missing dates"][0] == "warn" and "3 missing" in st["missing dates"][1]


def test_empty_frame_fails_gracefully():
    assert not Q.validate_prices(_clean().iloc[0:0]).passed


def test_silver_reconciliation_and_gold():
    raw = pd.concat([_clean()] * 2)
    assert Q.silver_reconciliation(raw, _clean()).passed
    assert not Q.silver_reconciliation(_clean(), pd.concat([_clean()] * 2)).passed
    adv = pd.DataFrame({"commodity": ["Cotton"], "market": ["Akola"], "last_price": [100.0], "predicted_price": [102.0],
                        "change_pct": [2.0], "action": ["WAIT"], "confidence": ["high"]})
    fc = pd.DataFrame({"commodity": "Cotton", "market": "Akola", "yhat": [100.0] * 7, "lower": [99.0] * 7, "upper": [101.0] * 7})
    assert Q.validate_gold(adv, fc).passed
    bad = adv.assign(action="BUY", change_pct=50.0)
    s = {n: st for n, st, _ in Q.validate_gold(bad, fc).checks}
    assert s["valid action codes"] == "fail" and s["change_pct consistent with prices"] == "fail"
