"""Mandi Arrival Intelligence (P7). Works only when real arrival data exists; never fabricates it."""
from __future__ import annotations

import numpy as np
import pandas as pd


def normalize_arrivals(df: pd.DataFrame) -> pd.DataFrame:
    """Accept commodity, market, date + arrivals_qtl | arrivals_tonnes | arrivals(quintals)."""
    d = df.copy()
    d.columns = [str(c).strip().lower() for c in d.columns]
    if "arrivals_qtl" not in d.columns:
        if "arrivals_tonnes" in d.columns:
            d["arrivals_qtl"] = pd.to_numeric(d["arrivals_tonnes"], errors="coerce") * 10  # 1 tonne = 10 quintals
        elif "arrivals" in d.columns:
            d["arrivals_qtl"] = pd.to_numeric(d["arrivals"], errors="coerce")
        else:
            raise ValueError("no arrivals column (arrivals_qtl, arrivals_tonnes or arrivals)")
    for c in ("commodity", "market", "date"):
        if c not in d.columns:
            raise ValueError(f"missing column: {c}")
    d["date"] = pd.to_datetime(d["date"], errors="coerce", dayfirst=True)
    d["arrivals_qtl"] = pd.to_numeric(d["arrivals_qtl"], errors="coerce")
    d = d.dropna(subset=["date", "arrivals_qtl"])
    d = d[d["arrivals_qtl"] >= 0]
    return d[["commodity", "market", "date", "arrivals_qtl"]].reset_index(drop=True)


def has_arrivals(df) -> bool:
    return df is not None and len(df) > 0 and "arrivals_qtl" in df.columns


def filter_arrivals(df, crop=None, market=None, start=None, end=None) -> pd.DataFrame:
    d = df
    if crop:
        d = d[d["commodity"] == crop]
    if market:
        d = d[d["market"] == market]
    if start is not None:
        d = d[d["date"] >= pd.Timestamp(start)]
    if end is not None:
        d = d[d["date"] <= pd.Timestamp(end)]
    return d


def daily_arrivals(df, crop, market=None, start=None, end=None) -> pd.Series:
    d = filter_arrivals(df, crop, market, start, end)
    return d.groupby("date")["arrivals_qtl"].sum().sort_index()


def weekly_arrivals(df, crop, market=None, start=None, end=None) -> pd.Series:
    s = daily_arrivals(df, crop, market, start, end)
    return s.resample("W").sum() if len(s) else s


def compare_by(df, by: str, crop=None, market=None, start=None, end=None) -> pd.DataFrame:
    """Total and average-per-reported-day arrivals grouped by 'market' or 'commodity'."""
    if by not in ("market", "commodity"):
        raise ValueError("by must be 'market' or 'commodity'")
    d = filter_arrivals(df, crop, market, start, end)
    if d.empty:
        return pd.DataFrame(columns=[by, "total_qtl", "avg_per_day_qtl", "days"])
    g = d.groupby([by, "date"])["arrivals_qtl"].sum().groupby(level=0)
    out = pd.DataFrame({"total_qtl": g.sum(), "avg_per_day_qtl": g.mean(), "days": g.size()}).reset_index()
    return out.sort_values("total_qtl", ascending=False).reset_index(drop=True)


def detect_unusual(series: pd.Series, window: int = 28, z_thresh: float = 3.5, min_points: int = 56) -> pd.DataFrame:
    """Flag days far from the trailing median (robust z-score via MAD). Needs enough history."""
    cols = ["date", "value", "baseline", "robust_z"]
    s = series.dropna()
    if len(s) < min_points:
        return pd.DataFrame(columns=cols)
    out = []
    v = s.to_numpy(dtype=float)
    for i in range(window, len(v)):
        base = v[i - window:i]
        med = np.median(base)
        mad = np.median(np.abs(base - med))
        if mad == 0:
            continue
        z = 0.6745 * (v[i] - med) / mad
        if abs(z) >= z_thresh:
            out.append((s.index[i], v[i], med, z))
    return pd.DataFrame(out, columns=cols)


def price_vs_arrival(arrivals: pd.DataFrame, prices: pd.DataFrame, crop: str, market: str,
                     min_weeks: int = 20) -> dict:
    """Spearman correlation of weekly arrivals vs weekly average modal price (association only)."""
    note = "Association only: arrivals and prices can move together without one causing the other."
    a = weekly_arrivals(arrivals, crop, market)
    p = prices[(prices["commodity"] == crop) & (prices["market"] == market)]
    if a.empty or p.empty:
        return {"status": "insufficient", "rho": None, "n": 0, "note": "No overlapping data. " + note}
    pw = p.groupby("date")["modal_price"].mean().resample("W").mean()
    j = pd.concat([a, pw], axis=1, keys=["arrivals", "price"]).dropna()
    if len(j) < min_weeks:
        return {"status": "insufficient", "rho": None, "n": len(j),
                "note": f"Only {len(j)} overlapping weeks (need {min_weeks}). " + note}
    return {"status": "ok", "rho": float(j["arrivals"].corr(j["price"], method="spearman")),
            "n": len(j), "note": note}
