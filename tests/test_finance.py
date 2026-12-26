import numpy as np
import pandas as pd
import pytest

from kplib import finance


def test_gross_and_net_with_all_costs():
    r = finance.net_realization(20, 6000, transport_total=2000, other_per_quintal=10, other_flat=100)
    assert r["gross"] == 120000
    assert r["other"] == 20 * 10 + 100
    assert r["net_known"] == 120000 - 2000 - 300
    assert r["complete"] and r["unknown_costs"] == []


def test_unknown_expenses_are_not_treated_as_zero():
    r = finance.net_realization(10, 5000)
    assert r["gross"] == 50000
    assert r["transport"] is None and r["other"] is None
    assert set(r["unknown_costs"]) == {"transport", "other"}
    assert not r["complete"]
    assert r["net_known"] == 50000  # net on KNOWN costs only; flagged incomplete


def test_explicit_zero_is_a_known_cost():
    r = finance.net_realization(10, 5000, transport_total=0, other_flat=0)
    assert r["complete"] and r["net_known"] == 50000


@pytest.mark.parametrize("q,p", [(None, 100), (10, None), (-1, 100), (10, float("nan")), ("x", 5)])
def test_missing_or_invalid_inputs_give_no_value(q, p):
    r = finance.net_realization(q, p, 10, 1, 1)
    assert r["gross"] is None and r["net_known"] is None and not r["complete"]


def test_negative_expense_rejected():
    with pytest.raises(ValueError):
        finance.net_realization(10, 100, transport_total=-5)


def _quotes():
    return pd.DataFrame({"market": ["A", "B", "C"], "date": pd.to_datetime(["2026-12-19"] * 3),
                         "modal_price": [6000.0, 6100.0, np.nan], "min_price": [5900, 6000, np.nan],
                         "max_price": [6100, 6200, np.nan]})


def test_compare_multiple_mandis_and_best_net_uses_transport():
    # B has a higher price but much higher transport: A should win on net.
    df = finance.compare_mandis(_quotes(), 10, {"A": 100, "B": 2000}, 0, 0, all_markets=["A", "B", "C", "D"])
    best = finance.best_net(df)
    assert best["market"] == "A" and best["ranking_complete"] is True  # ranked among mandis that have a price
    assert df.loc[df["market"] == "C", "status"].iloc[0] == "price_unavailable"
    assert df.loc[df["market"] == "D", "status"].iloc[0] == "price_unavailable"  # mandi absent from quotes
    assert df.loc[df["market"] == "B", "diff_vs_best_modal"].iloc[0] == 0
    assert df.loc[df["market"] == "A", "diff_vs_best_modal"].iloc[0] == -100


def test_ranking_flags_unknown_expenses():
    df = finance.compare_mandis(_quotes(), 10, {"A": 100})  # B transport unknown
    best = finance.best_net(df)
    assert best["reason"] == "some_expenses_unknown" and not best["ranking_complete"]


def test_stale_price_excluded_from_best():
    q = _quotes().iloc[:2].copy()
    q.loc[1, "date"] = pd.Timestamp("2026-12-01")
    df = finance.compare_mandis(q, 10, {"A": 0, "B": 0}, 0, 0)
    assert df.loc[df["market"] == "B", "status"].iloc[0] == "stale"
    assert finance.best_net(df)["market"] == "A"


def test_no_prices_at_all():
    df = finance.compare_mandis(pd.DataFrame(columns=["market", "date", "modal_price", "min_price", "max_price"]),
                                10, all_markets=["A"])
    assert finance.best_net(df)["market"] is None


def test_diff_vs_home_market():
    df = finance.compare_mandis(_quotes(), 5, home_market="A")
    assert df.loc[df["market"] == "B", "diff_vs_home"].iloc[0] == 100


def test_latest_quotes_picks_latest_per_market():
    p = pd.DataFrame({"commodity": ["Cotton"] * 4, "market": ["A", "A", "B", "B"],
                      "date": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-01", "2026-01-03"]),
                      "modal_price": [1, 2, 3, 4]})
    q = finance.latest_quotes(p, "Cotton").set_index("market")
    assert q.loc["A", "modal_price"] == 2 and q.loc["B", "modal_price"] == 4
    assert finance.latest_quotes(p, "Gram").empty
