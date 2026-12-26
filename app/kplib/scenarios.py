"""Sell-decision scenarios (P5). Reuses kp_core forecasting and kplib.finance maths."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import finance
from .evaluation import empirical_band, evaluate_models

MIN_HISTORY = 90


def forecast_points(series: pd.Series, horizons=(7, 14)) -> dict:
    """Forecast per horizon with model, validation metrics and (if supported) an 80% band."""
    import kp_core

    if len(series) < MIN_HISTORY:
        return {"status": "insufficient_data", "n_points": len(series), "points": {}}
    y = series.to_numpy(dtype=float)
    points = {}
    for h in horizons:
        try:
            res = kp_core.forecast_best(series, horizon=h)
        except ValueError:
            continue
        yhat = float(res["forecast"]["yhat"].iloc[-1])
        fn = kp_core.MODELS[res["model"]]
        band = empirical_band(y, fn, h)
        met = evaluate_models(y, {"naive": kp_core.MODELS["naive"], res["model"]: fn}, h)
        mrow = met[met["model"] == res["model"]].iloc[0]
        lo = yhat * (1 + band["lo_pct"] / 100) if band["supported"] else None
        hi = yhat * (1 + band["hi_pct"] / 100) if band["supported"] else None
        points[h] = {"horizon": h, "yhat": yhat, "lo": lo, "hi": hi, "model": res["model"],
                     "mae": float(mrow["mae"]), "rmse": float(mrow["rmse"]), "mape": float(mrow["mape"]),
                     "beats_naive": None if (res["model"] == "naive" or mrow["beats_naive"] is None) else bool(mrow["beats_naive"]),
                     "n_origins": int(mrow["n_origins"]), "band": band}
    return {"status": "ok" if points else "insufficient_data", "n_points": len(series), "points": points}


@dataclass
class Expenses:
    transport_per_quintal: float | None = None
    other_per_quintal: float | None = None
    flat_per_sale: float | None = None


def _sale(qty, price, exp):
    """One sale event of `qty` quintals at `price` (flat charge applies once if qty > 0)."""
    if qty <= 0:
        return {"gross": 0.0, "expenses": 0.0, "net_known": 0.0, "complete": True, "unknown_costs": []}
    t_total = None if exp.transport_per_quintal is None else exp.transport_per_quintal * qty
    r = finance.net_realization(qty, price, t_total, exp.other_per_quintal, exp.flat_per_sale)
    r["expenses"] = (r["transport"] or 0.0) + (r["other"] or 0.0)
    return r


def _combine(parts):
    return {"gross": sum(p["gross"] for p in parts), "expenses": sum(p["expenses"] for p in parts),
            "net_known": sum(p["net_known"] for p in parts), "complete": all(p["complete"] for p in parts),
            "unknown_costs": sorted({u for p in parts for u in p["unknown_costs"]})}


def build_scenarios(quantity: float, today_price: float, forecasts: dict | None, exp: Expenses,
                    sell_pct_today: float = 50.0, later_horizon: int = 7) -> pd.DataFrame:
    """Scenario table. Ranges are None unless an empirically supported band exists."""
    if quantity is None or quantity <= 0:
        raise ValueError("quantity must be positive")
    if not 0 <= sell_pct_today <= 100:
        raise ValueError("sell_pct_today must be between 0 and 100")
    pts = (forecasts or {}).get("points", {})
    q_today = quantity * sell_pct_today / 100.0
    q_rest = quantity - q_today

    defs = [("today", "Sell 100% today", [(quantity, 0)]),
            ("h7", "Sell 100% after 7 days", [(quantity, 7)]),
            ("h14", "Sell 100% after 14 days", [(quantity, 14)]),
            ("split", f"Sell {sell_pct_today:.0f}% today, rest after {later_horizon} days",
             [(q_today, 0), (q_rest, later_horizon)])]
    rows = []
    for key, label, parts in defs:
        needed = {h for _, h in parts if h > 0 and _ > 0}
        if any(h not in pts for h in needed):
            rows.append({"key": key, "label": label, "status": "forecast_unavailable"})
            continue
        point, low, high = [], [], []
        band_ok = True
        for qty, h in parts:
            if h == 0:
                p = lo = hi = today_price
            else:
                fp = pts[h]
                p, lo, hi = fp["yhat"], fp["lo"], fp["hi"]
                band_ok &= (lo is not None and hi is not None) or qty <= 0
            point.append(_sale(qty, p, exp))
            low.append(_sale(qty, lo if lo is not None else p, exp))
            high.append(_sale(qty, hi if hi is not None else p, exp))
        c, cl, ch = _combine(point), _combine(low), _combine(high)
        rows.append({"key": key, "label": label, "status": "ok", "gross": c["gross"],
                     "expenses": c["expenses"], "net_known": c["net_known"], "complete": c["complete"],
                     "unknown_costs": c["unknown_costs"],
                     "net_low": cl["net_known"] if band_ok else None,
                     "net_high": ch["net_known"] if band_ok else None,
                     "gross_low": cl["gross"] if band_ok else None,
                     "gross_high": ch["gross"] if band_ok else None})
    df = pd.DataFrame(rows)
    base = df.loc[df["key"] == "today", "net_known"].iloc[0]
    df["diff_vs_today"] = df["net_known"].apply(lambda v: None if pd.isna(v) else v - base)
    df["upside_vs_today"] = df["net_high"].apply(lambda v: None if v is None or pd.isna(v) else v - base) \
        if "net_high" in df else None
    df["downside_vs_today"] = df["net_low"].apply(lambda v: None if v is None or pd.isna(v) else v - base) \
        if "net_low" in df else None
    return df
