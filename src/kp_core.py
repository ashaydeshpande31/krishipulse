"""KrishiPulse core logic: cleaning, forecasting and sell/wait advice.

Pure pandas + numpy so it runs the same on a laptop, in tests and in a
Databricks notebook.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

HORIZON_DEFAULT = 7

COLUMN_ALIASES = {
    "state": ["state", "state_name"],
    "district": ["district", "district_name"],
    "market": ["market", "market_name", "mandi"],
    "commodity": ["commodity", "commodity_name", "crop"],
    "variety": ["variety"],
    "date": ["arrival_date", "date", "price_date", "reported_date"],
    "min_price": ["min_price", "min_x0020_price", "minimum_price", "min"],
    "max_price": ["max_price", "max_x0020_price", "maximum_price", "max"],
    "modal_price": ["modal_price", "modal_x0020_price", "modal", "price"],
}


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Map messy Agmarknet-style headers onto our standard column names."""
    cleaned = {}
    for col in df.columns:
        key = re.sub(r"\(.*?\)", "", str(col)).strip().lower()
        key = re.sub(r"[^a-z0-9]+", "_", key).strip("_")
        cleaned[col] = key
    df = df.rename(columns=cleaned)
    rename = {}
    for std, aliases in COLUMN_ALIASES.items():
        for a in aliases:
            if a in df.columns and std not in df.columns and a not in rename:
                rename[a] = std
                break
    return df.rename(columns=rename)


def clean_prices(raw: pd.DataFrame) -> pd.DataFrame:
    """Return a tidy price table: one row per date/market/commodity/variety."""
    df = normalize_columns(raw.copy())
    needed = ["date", "market", "commodity", "modal_price"]
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    for opt in ["state", "district", "variety"]:
        if opt not in df.columns:
            df[opt] = ""
    for p in ["min_price", "max_price"]:
        if p not in df.columns:
            df[p] = np.nan

    df["date"] = pd.to_datetime(df["date"], dayfirst=True, errors="coerce")
    for p in ["min_price", "max_price", "modal_price"]:
        df[p] = pd.to_numeric(df[p], errors="coerce")
    for t in ["state", "district", "market", "commodity", "variety"]:
        df[t] = df[t].astype(str).str.strip()

    df = df.dropna(subset=["date", "modal_price"])
    df = df[df["modal_price"] > 0]
    df = df.drop_duplicates(subset=["date", "market", "commodity", "variety"], keep="last")

    # Drop obvious data-entry outliers per commodity/market.
    med = df.groupby(["commodity", "market"])["modal_price"].transform("median")
    df = df[(df["modal_price"] <= 5 * med) & (df["modal_price"] >= 0.2 * med)]

    cols = ["date", "state", "district", "market", "commodity", "variety",
            "min_price", "max_price", "modal_price"]
    return df[cols].sort_values(["commodity", "market", "date"]).reset_index(drop=True)


def daily_series(df: pd.DataFrame, commodity: str, market: str) -> pd.Series:
    """Daily modal price for one commodity/market, gaps forward-filled (max 7 days)."""
    sub = df[(df["commodity"] == commodity) & (df["market"] == market)]
    if sub.empty:
        return pd.Series(dtype=float)
    s = sub.groupby("date")["modal_price"].mean().sort_index()
    full = pd.date_range(s.index.min(), s.index.max(), freq="D")
    return s.reindex(full).ffill(limit=7).dropna()


# ---------------------------------------------------------------- models ---
def _naive(y: np.ndarray, h: int) -> np.ndarray:
    return np.repeat(y[-1], h)


def _ma7(y: np.ndarray, h: int) -> np.ndarray:
    return np.repeat(y[-7:].mean(), h)


def _damped_trend(y: np.ndarray, h: int, phi: float = 0.9) -> np.ndarray:
    window = y[-14:]
    slope = np.polyfit(np.arange(len(window)), window, 1)[0]
    steps = np.cumsum(phi ** np.arange(1, h + 1))
    return y[-1] + slope * steps


MODELS = {"naive": _naive, "moving_avg_7": _ma7, "damped_trend": _damped_trend}


def backtest(y: np.ndarray, horizon: int = HORIZON_DEFAULT, folds: int = 4) -> dict:
    """Rolling-origin MAPE (%) per model. NaN when there is too little history."""
    out = {}
    for name, fn in MODELS.items():
        errs = []
        for i in range(folds):
            cut = len(y) - horizon * (i + 1)
            if cut < 30:
                break
            pred = fn(y[:cut], horizon)
            actual = y[cut:cut + horizon]
            errs.append(np.mean(np.abs(pred - actual) / actual) * 100)
        out[name] = float(np.mean(errs)) if errs else float("nan")
    return out


def forecast_best(series: pd.Series, horizon: int = HORIZON_DEFAULT, folds: int = 4) -> dict:
    """Pick the model with the lowest backtest MAPE and forecast `horizon` days."""
    if len(series) < 30:
        raise ValueError("Need at least 30 daily points to forecast")
    y = series.to_numpy(dtype=float)
    scores = backtest(y, horizon, folds)
    valid = {k: v for k, v in scores.items() if not np.isnan(v)}
    best = min(valid, key=valid.get) if valid else "naive"
    yhat = MODELS[best](y, horizon)
    sigma = float(np.std(np.diff(y[-30:])))
    k = np.arange(1, horizon + 1)
    band = 1.28 * sigma * np.sqrt(k)
    dates = pd.date_range(series.index[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
    fc = pd.DataFrame({"date": dates, "yhat": yhat,
                       "lower": np.maximum(yhat - band, 0), "upper": yhat + band})
    return {"model": best, "mape": valid.get(best, float("nan")), "scores": scores, "forecast": fc}


def advise(last_price: float, predicted_price: float, mape: float) -> dict:
    """Turn a forecast into a simple SELL_NOW / HOLD / WAIT hint."""
    change = (predicted_price - last_price) / last_price * 100
    if change >= 2.0:
        action = "WAIT"
    elif change <= -2.0:
        action = "SELL_NOW"
    else:
        action = "HOLD"
    if np.isnan(mape):
        conf = "low"
    elif mape < 4:
        conf = "high"
    elif mape < 8:
        conf = "medium"
    else:
        conf = "low"
    return {"action": action, "change_pct": float(change), "confidence": conf}


def template_summary(commodity: str, market: str, last: float, change_pct: float,
                     action: str, horizon: int = HORIZON_DEFAULT) -> tuple[str, str]:
    """Rule-based English + Marathi summary (used when the LLM is unavailable)."""
    direction = abs(change_pct)
    if action == "WAIT":
        en = (f"{commodity} at {market} is ₹{last:,.0f}/quintal. Prices may rise about "
              f"{direction:.1f}% over the next {horizon} days, so consider waiting to sell.")
        mr = (f"{market} बाजारात {commodity}चा भाव ₹{last:,.0f}/क्विंटल आहे. पुढील {horizon} दिवसांत "
              f"सुमारे {direction:.1f}% वाढ होण्याची शक्यता आहे, त्यामुळे थांबून विक्री करण्याचा विचार करा.")
    elif action == "SELL_NOW":
        en = (f"{commodity} at {market} is ₹{last:,.0f}/quintal. Prices may fall about "
              f"{direction:.1f}% over the next {horizon} days, so consider selling soon.")
        mr = (f"{market} बाजारात {commodity}चा भाव ₹{last:,.0f}/क्विंटल आहे. पुढील {horizon} दिवसांत "
              f"सुमारे {direction:.1f}% घसरण होण्याची शक्यता आहे, त्यामुळे लवकर विक्री करण्याचा विचार करा.")
    else:
        en = (f"{commodity} at {market} is ₹{last:,.0f}/quintal. Little change is expected over "
              f"the next {horizon} days.")
        mr = (f"{market} बाजारात {commodity}चा भाव ₹{last:,.0f}/क्विंटल आहे. पुढील {horizon} दिवसांत "
              f"फारसा बदल अपेक्षित नाही.")
    en += " This is an indicative estimate, not financial advice."
    mr += " हा अंदाज केवळ माहितीसाठी आहे."
    return en, mr


def forecast_all(clean: pd.DataFrame, horizon: int = HORIZON_DEFAULT, on_result=None):
    """Forecast every commodity/market pair.

    Returns (forecasts, model_scores, facts) DataFrames. `on_result(commodity,
    market, result, fact)` is called per pair (used for MLflow logging).
    """
    fc_rows, score_rows, fact_rows = [], [], []
    for (commodity, market), _ in clean.groupby(["commodity", "market"]):
        s = daily_series(clean, commodity, market)
        if len(s) < 60:
            continue
        res = forecast_best(s, horizon)
        fc = res["forecast"].copy()
        fc.insert(0, "market", market)
        fc.insert(0, "commodity", commodity)
        fc_rows.append(fc)
        for name, m in res["scores"].items():
            score_rows.append({"commodity": commodity, "market": market, "model": name,
                               "mape": m, "selected": name == res["model"]})
        last = float(s.iloc[-1])
        pred = float(res["forecast"]["yhat"].iloc[-1])
        adv = advise(last, pred, res["mape"])
        fact = {"commodity": commodity, "market": market, "last_date": s.index[-1],
                "last_price": last, "predicted_price": pred, "model": res["model"],
                "mape": res["mape"], "action": adv["action"],
                "change_pct": adv["change_pct"], "confidence": adv["confidence"]}
        fact_rows.append(fact)
        if on_result:
            on_result(commodity, market, res, fact)
    if not fact_rows:
        raise ValueError("No commodity/market pair had enough history (60+ days)")
    return (pd.concat(fc_rows, ignore_index=True), pd.DataFrame(score_rows),
            pd.DataFrame(fact_rows))
