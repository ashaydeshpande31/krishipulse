import json
import os
import stat

import pandas as pd
import pytest

from kplib import alerts as AL
from kplib import profile as P

CROPS = ["Cotton", "Soyabean"]
MANDIS = ["Achalpur", "Akola"]


def test_valid_profile_roundtrip_and_minimisation():
    p, err = P.validate_profile({"name": " Ashay <b>", "district": "Amravati", "village": "X", "language": "मराठी",
                                 "crops": ["Cotton", "Cotton"], "mandis": ["Akola"], "default_quantity": "25",
                                 "phone": "9999999999"}, CROPS, MANDIS)
    assert err == [] and p["name"] == "Ashay b" and p["crops"] == ["Cotton"] and p["default_quantity"] == 25.0
    assert "phone" not in p  # unknown keys dropped


@pytest.mark.parametrize("field,val", [("district", "Paris"), ("language", "French"), ("crops", ["Wheat"]),
                                       ("mandis", ["Nowhere"]), ("default_quantity", -5), ("default_quantity", "abc"),
                                       ("default_quantity", 10 ** 9), ("crops", "Cotton")])
def test_invalid_fields_reported(field, val):
    _, err = P.validate_profile({field: val}, CROPS, MANDIS)
    assert field in err


def test_store_persists_updates_and_deletes(tmp_path):
    s = P.ProfileStore(tmp_path)
    pid = s.new_id()
    prof, _ = P.validate_profile({"crops": ["Cotton"]}, CROPS, MANDIS)
    s.save(pid, prof)
    assert s.load(pid)["crops"] == ["Cotton"]
    prof["village"] = "Y"
    s.save(pid, prof)
    assert s.load(pid)["village"] == "Y"
    if os.name == "posix":
        assert stat.S_IMODE((tmp_path / f"{pid}.json").stat().st_mode) == 0o600
    assert s.delete(pid) and s.load(pid) is None and not s.delete(pid)


@pytest.mark.parametrize("bad", ["../etc/passwd", "", "abc", None, "G" * 32])
def test_store_rejects_path_traversal_ids(tmp_path, bad):
    with pytest.raises(ValueError):
        P.ProfileStore(tmp_path).load(bad)


def test_import_profile():
    p, err = P.import_profile(json.dumps({"crops": ["Cotton"]}), CROPS, MANDIS)
    assert err == [] and p["crops"] == ["Cotton"]
    assert P.import_profile("not json", CROPS, MANDIS) == (None, ["file"])
    assert P.import_profile("[1,2]", CROPS, MANDIS) == (None, ["file"])


def _prices(vals, crop="Cotton", market="Akola"):
    idx = pd.date_range("2026-12-01", periods=len(vals))
    return pd.DataFrame({"commodity": crop, "market": market, "date": idx, "modal_price": vals})


def test_threshold_rules():
    pr = _prices([6000.0] * 10 + [6500.0])
    a = AL.evaluate_rules([AL.Rule("above", "Cotton", "Akola", 6400), AL.Rule("below", "Cotton", "Akola", 5000)], pr)
    assert [x.kind for x in a] == ["above"] and "₹6,500" in a[0].message_en and "₹6,500" in a[0].message_mr
    assert AL.evaluate_rules([AL.Rule("above", "Cotton", "Akola", 7000)], pr) == []


def test_movement_rule_needs_history_and_threshold():
    pr = _prices([6000.0] * 5 + [6000, 6000, 6000, 6000, 6600])
    assert len(AL.evaluate_rules([AL.Rule("move", "Cotton", "Akola", 5)], pr)) == 1
    assert AL.evaluate_rules([AL.Rule("move", "Cotton", "Akola", 20)], pr) == []
    assert AL.evaluate_rules([AL.Rule("move", "Cotton", "Akola", 5)], _prices([6000.0] * 5)) == []


def test_missing_market_and_arrival_without_data_do_not_alert():
    assert AL.evaluate_rules([AL.Rule("above", "Cotton", "Nowhere", 1)], _prices([1.0, 2.0])) == []
    assert AL.evaluate_rules([AL.Rule("arrival", "Cotton", "Akola")], _prices([1.0, 2.0]), None) == []


def test_unusual_arrival_alert_recent_only():
    idx = pd.date_range("2026-01-01", periods=100)
    v = [500.0 + (i % 7) for i in range(100)]
    v[-1] = 6000.0
    arr = pd.DataFrame({"commodity": "Cotton", "market": "Akola", "date": idx, "arrivals_qtl": v})
    a = AL.evaluate_rules([AL.Rule("arrival", "Cotton", "Akola")], _prices([1.0, 2.0]), arr)
    assert len(a) == 1 and a[0].kind == "arrival"


@pytest.mark.parametrize("args", [("nope", "C", "M", 1), ("above", "C", "M", 0), ("move", "C", "M", 150)])
def test_invalid_rules_rejected(args):
    with pytest.raises(ValueError):
        AL.Rule(*args)


def test_dedupe_and_delivery_failure_is_retried(tmp_path):
    pr = _prices([6000.0] * 3 + [6500.0])
    alerts = AL.evaluate_rules([AL.Rule("above", "Cotton", "Akola", 6400)], pr)
    state = AL.AlertState(tmp_path / "s.json")
    boom = {"n": 0}

    def flaky(a):
        boom["n"] += 1
        raise ConnectionError("down")

    sent, failed = AL.dispatch(alerts, flaky, state)
    assert sent == [] and len(failed) == 1 and state.filter_new(alerts)  # still pending -> will retry
    ok = []
    sent, failed = AL.dispatch(alerts, ok.append, state)
    assert len(sent) == 1 and failed == []
    sent, _ = AL.dispatch(alerts, ok.append, AL.AlertState(tmp_path / "s.json"))  # new process, same file
    assert sent == [] and len(ok) == 1  # no duplicate notification


def test_daily_summary_uses_real_rows_and_handles_empty():
    adv = pd.DataFrame({"commodity": ["Cotton"], "market": ["Akola"], "last_date": ["2026-12-19"],
                        "last_price": [6000.0], "change_pct": [1.5]})
    en, mr = AL.daily_summary(adv)
    assert "₹6,000" in en and "+1.5%" in en and "₹6,000" in mr and "2026-12-19" in en
    assert "No market data" in AL.daily_summary(adv, crops=["Gram"])[0]
