"""Net-realization maths (P4). Single source of truth, reused by the scenario simulator (P5).

Rules: never invent a price, distance or charge. An expense the user did not enter is
*unknown* (None), not zero. Results then show "net on known costs" and flag it incomplete.
"""
from __future__ import annotations

import math

import pandas as pd


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) or math.isinf(v) else v


def _expense(x, name):
    v = _num(x)
    if v is not None and v < 0:
        raise ValueError(f"{name} cannot be negative")
    return v


def gross_value(quantity, price):
    q, p = _num(quantity), _num(price)
    if q is None or p is None or q < 0 or p < 0:
        return None
    return q * p


def net_realization(quantity, price, transport_total=None, other_per_quintal=None, other_flat=None) -> dict:
    """Gross - transport - other expenses. Unknown (None) expenses are reported, not assumed 0."""
    transport = _expense(transport_total, "transport")
    per_q = _expense(other_per_quintal, "other expenses per quintal")
    flat = _expense(other_flat, "flat charges")
    gross = gross_value(quantity, price)
    q = _num(quantity)

    other = None
    if per_q is not None or flat is not None:
        other = (per_q * q if (per_q is not None and q is not None) else 0.0) + (flat or 0.0)

    unknown = []
    if transport is None:
        unknown.append("transport")
    if other is None:
        unknown.append("other")
    if gross is None:
        return {"gross": None, "transport": transport, "other": other, "net_known": None,
                "unknown_costs": unknown, "complete": False}
    net_known = gross - (transport or 0.0) - (other or 0.0)
    return {"gross": gross, "transport": transport, "other": other, "net_known": net_known,
            "unknown_costs": unknown, "complete": not unknown}


def latest_quotes(prices: pd.DataFrame, crop: str) -> pd.DataFrame:
    """Latest quote per mandi for one crop: market, date, modal_price, min_price, max_price."""
    df = prices[prices["commodity"] == crop]
    if df.empty:
        return pd.DataFrame(columns=["market", "date", "modal_price", "min_price", "max_price"])
    for c in ("min_price", "max_price"):
        if c not in df.columns:
            df = df.assign(**{c: float("nan")})
    idx = df.groupby("market")["date"].idxmax()
    return df.loc[idx, ["market", "date", "modal_price", "min_price", "max_price"]].reset_index(drop=True)


def compare_mandis(quotes: pd.DataFrame, quantity, transport_by_market: dict | None = None,
                   other_per_quintal=None, other_flat=None, home_market: str | None = None,
                   stale_days: int = 7, all_markets: list[str] | None = None) -> pd.DataFrame:
    """One row per mandi with gross, expenses (separate), net on known costs and rank."""
    transport_by_market = transport_by_market or {}
    q = quotes.copy()
    markets = list(all_markets) if all_markets else list(q["market"])
    ref = pd.to_datetime(q["date"]).max() if len(q) else None
    rows = []
    for m in markets:
        r = q[q["market"] == m]
        price = _num(r["modal_price"].iloc[0]) if len(r) else None
        lo = _num(r["min_price"].iloc[0]) if len(r) else None
        hi = _num(r["max_price"].iloc[0]) if len(r) else None
        d = pd.to_datetime(r["date"].iloc[0]) if len(r) else pd.NaT
        status = "ok"
        if price is None or price <= 0:
            status, price = "price_unavailable", None
        elif ref is not None and pd.notna(d) and (ref - d).days > stale_days:
            status = "stale"
        calc = net_realization(quantity, price, transport_by_market.get(m), other_per_quintal, other_flat)
        rows.append({"market": m, "date": d, "status": status, "modal_price": price,
                     "min_price": lo, "max_price": hi, **calc})
    df = pd.DataFrame(rows)
    ok = df["status"] == "ok"
    best_modal = df.loc[ok, "modal_price"].max() if ok.any() else None
    df["diff_vs_best_modal"] = df["modal_price"].apply(
        lambda p: None if (p is None or pd.isna(p) or best_modal is None) else p - best_modal)
    if home_market and (df["market"] == home_market).any():
        hp = df.loc[df["market"] == home_market, "modal_price"].iloc[0]
        df["diff_vs_home"] = df["modal_price"].apply(
            lambda p: None if (p is None or pd.isna(p) or hp is None or pd.isna(hp)) else p - hp)
    else:
        df["diff_vs_home"] = None
    df["rank_net"] = df["net_known"].where(ok).rank(ascending=False, method="min")
    return df


def best_net(df: pd.DataFrame) -> dict:
    """Best mandi by net on known costs (only mandis with a fresh, available price)."""
    ok = df[(df["status"] == "ok") & df["net_known"].notna()]
    if ok.empty:
        return {"market": None, "net_known": None, "ranking_complete": False, "reason": "no_prices"}
    row = ok.loc[ok["net_known"].idxmax()]
    return {"market": row["market"], "net_known": float(row["net_known"]),
            "ranking_complete": bool(ok["complete"].all()),
            "reason": "ok" if ok["complete"].all() else "some_expenses_unknown"}
