"""KrishiPulse core logic: cleaning, forecasting and sell/wait advice.

Pure pandas + numpy so it runs the same on a laptop, in tests and in a
Databricks notebook.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

HORIZON_DEFAULT = 7
MAX_HORIZON = 14                 # forecasts are supported for 1..14 days (UI offers 7 and 14)
MODEL_VERSION = "2026.12-p3"     # bump when a model or the evaluation method changes
MIN_TRAIN = 30                   # earliest training window used by any evaluation fold
MIN_HISTORY_DAYS = 60            # absolute floor of usable daily points to forecast
MIN_OBSERVED_SHARE = 0.6         # share of days that must be real observations, not forward-fill
MAX_STALE_DAYS = 14              # newest price may be at most this old when `as_of` is given
RIDGE_LAGS = 14
RIDGE_ALPHA = 1.0
MIN_RIDGE_SAMPLES = 30
INSUFFICIENT_HISTORY_MSG = "Not enough historical data to generate a reliable forecast."


class InsufficientHistoryError(ValueError):
    """Raised instead of returning a forecast that would not be reliable."""


# Optional columns carried through cleaning when present (bronze/silver provenance).
PROVENANCE_COLS = ["commodity_raw", "source", "ingested_at", "is_synthetic"]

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
    df = df.dropna(subset=["date", "modal_price", "market", "commodity"])
    for t in ["state", "district", "market", "commodity", "variety"]:
        df[t] = df[t].fillna("").astype(str).str.strip()
    df = df[df["modal_price"] > 0]
    df = df.drop_duplicates(subset=["date", "market", "commodity", "variety"], keep="last")

    # Drop obvious data-entry outliers per commodity/market.
    med = df.groupby(["commodity", "market"])["modal_price"].transform("median")
    df = df[(df["modal_price"] <= 5 * med) & (df["modal_price"] >= 0.2 * med)]

    cols = ["date", "state", "district", "market", "commodity", "variety",
            "min_price", "max_price", "modal_price"]
    cols += [c for c in PROVENANCE_COLS if c in df.columns]
    return df[cols].sort_values(["commodity", "market", "date"]).reset_index(drop=True)


def daily_series(df: pd.DataFrame, commodity: str, market: str) -> pd.Series:
    """Daily modal price for one commodity/market, gaps forward-filled (max 7 days).

    If a longer gap exists, only the contiguous run ending at the last date is kept.
    """
    sub = df[(df["commodity"] == commodity) & (df["market"] == market)]
    if sub.empty:
        return pd.Series(dtype=float)
    s = sub.groupby("date")["modal_price"].mean().sort_index()
    full = pd.date_range(s.index.min(), s.index.max(), freq="D")
    filled = s.reindex(full).ffill(limit=7)
    if filled.isna().any():
        filled = filled.iloc[filled.isna().to_numpy().nonzero()[0][-1] + 1:]
    return filled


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


def _seasonal_damped(y: np.ndarray, h: int) -> np.ndarray:
    """Damped trend plus a weekly pattern learned from the last 28 days."""
    window = y[-28:]
    n = len(window)
    trend = np.polyval(np.polyfit(np.arange(n), window, 1), np.arange(n))
    resid = window - trend
    phase = np.arange(n) % 7
    season = np.array([resid[phase == p].mean() for p in range(7)])
    season -= season.mean()
    return _damped_trend(y, h) + season[(n + np.arange(h)) % 7]


def _seasonal_naive(y: np.ndarray, h: int) -> np.ndarray:
    """Repeat the last observed week (same weekday one week earlier)."""
    if len(y) < 7:
        raise ValueError("seasonal_naive needs at least 7 observations")
    return y[-7:][np.arange(h) % 7]


def _ridge_lag(y: np.ndarray, h: int) -> np.ndarray:
    """Ridge regression on lagged price ratios (direct multi-step, numpy only).

    For each step k in 1..h a separate ridge model maps the 14 most recent prices, each
    expressed relative to the latest price (y[t-j] / y[t] - 1), to the future return
    y[t+k] / y[t] - 1. Training windows only use observations inside `y`, so a model
    fitted on y[:cut] never sees later data. Raises ValueError when the history gives
    fewer than MIN_RIDGE_SAMPLES training windows for the longest step.
    """
    n, lags = len(y), RIDGE_LAGS
    if n - h - lags < MIN_RIDGE_SAMPLES:
        raise ValueError(f"ridge_lag needs at least {MIN_RIDGE_SAMPLES + h + lags} observations")
    t = np.arange(lags, n)  # candidate window ends; window t uses y[t-14 .. t]
    feats = np.stack([y[t - j] / y[t] - 1 for j in range(1, lags + 1)], axis=1)
    x_now = feats[-1]
    out = np.empty(h)
    for k in range(1, h + 1):
        rows = t <= n - 1 - k
        x, target = feats[rows], y[t[rows] + k] / y[t[rows]] - 1
        mu, sd = x.mean(axis=0), x.std(axis=0) + 1e-12
        xs = (x - mu) / sd
        w = np.linalg.solve(xs.T @ xs + RIDGE_ALPHA * np.eye(lags), xs.T @ (target - target.mean()))
        out[k - 1] = y[-1] * (1 + target.mean() + ((x_now - mu) / sd) @ w)
    return out


# Order matters: on equal validation MAE the earlier (simpler) model is selected.
MODELS = {"naive": _naive, "seasonal_naive": _seasonal_naive, "moving_avg_7": _ma7,
          "damped_trend": _damped_trend, "seasonal_damped": _seasonal_damped,
          "ridge_lag": _ridge_lag}


# ------------------------------------------------------------ evaluation ---
def _check_horizon(horizon: int) -> int:
    if isinstance(horizon, bool) or int(horizon) != horizon or not 1 <= horizon <= MAX_HORIZON:
        raise ValueError(f"horizon must be a whole number of days between 1 and {MAX_HORIZON}")
    return int(horizon)


def min_history_points(horizon: int = HORIZON_DEFAULT) -> int:
    """Minimum daily points for a reliable forecast: 30 to train + at least 2 test windows."""
    return max(MIN_HISTORY_DAYS, MIN_TRAIN + 2 * _check_horizon(horizon))


def chronological_split(n: int, horizon: int, folds: int = 4,
                        min_train: int = MIN_TRAIN) -> tuple[list[int], int | None]:
    """Rolling-origin split of a series of length n, strictly in time order.

    Fold i trains on y[:cut] and is scored on the next `horizon` points y[cut:cut+horizon],
    with cut = n - horizon * (i + 1). Test windows never overlap and no window is shuffled.
    The newest window is held out as the final TEST fold (never used to choose a model)
    when at least 3 folds fit; the older ones are VALIDATION folds used for selection.
    Returns (validation cuts oldest->newest, test cut or None).
    """
    horizon = _check_horizon(horizon)
    cuts = sorted(c for c in (n - horizon * (i + 1) for i in range(folds)) if c >= min_train)
    return (cuts[:-1], cuts[-1]) if len(cuts) >= 3 else (cuts, None)


def mae_rmse_mape(pred, actual) -> dict:
    """MAE, RMSE (same unit as price, Rs/quintal) and MAPE (%) of paired predictions."""
    pred, actual = np.asarray(pred, dtype=float), np.asarray(actual, dtype=float)
    if pred.shape != actual.shape or pred.size == 0:
        raise ValueError("pred and actual must be non-empty and the same length")
    err = pred - actual
    return {"mae": float(np.mean(np.abs(err))), "rmse": float(np.sqrt(np.mean(err ** 2))),
            "mape": float(np.mean(np.abs(err) / actual) * 100)}


def _fold_scores(fn, y: np.ndarray, cuts: list[int], horizon: int) -> dict:
    """Pooled metrics over folds; the model only ever receives y[:cut]."""
    preds = np.concatenate([fn(y[:c], horizon) for c in cuts])
    actual = np.concatenate([y[c:c + horizon] for c in cuts])
    return mae_rmse_mape(preds, actual)


def evaluate_models(y: np.ndarray, horizon: int = HORIZON_DEFAULT, folds: int = 4) -> pd.DataFrame:
    """Compare every model in MODELS on chronological folds (one row per model).

    Columns: model, eligible, n_val_folds, val_mae, val_rmse, val_mape, has_holdout,
    test_mae, test_rmse, test_mape. A model that cannot train on the available history
    (ValueError) is marked eligible=False with NaN metrics instead of being guessed.
    """
    y = np.asarray(y, dtype=float)
    val_cuts, test_cut = chronological_split(len(y), horizon, folds)
    keys = ["mae", "rmse", "mape"]
    rows = []
    for name, fn in MODELS.items():
        row = {"model": name, "eligible": False, "n_val_folds": len(val_cuts),
               "has_holdout": test_cut is not None}
        row.update({f"{p}_{k}": np.nan for p in ("val", "test") for k in keys})
        if val_cuts:
            try:
                val = _fold_scores(fn, y, val_cuts, horizon)
                test = _fold_scores(fn, y, [test_cut], horizon) if test_cut is not None else {}
            except ValueError:
                val = None
            if val is not None:
                row["eligible"] = True
                row.update({f"val_{k}": v for k, v in val.items()})
                row.update({f"test_{k}": v for k, v in test.items()})
        rows.append(row)
    return pd.DataFrame(rows)


def backtest(y: np.ndarray, horizon: int = HORIZON_DEFAULT, folds: int = 4) -> dict:
    """MAPE (%) per model over ALL chronological folds. NaN when there is too little history."""
    y = np.asarray(y, dtype=float)
    val_cuts, test_cut = chronological_split(len(y), horizon, folds)
    cuts = val_cuts + ([test_cut] if test_cut is not None else [])
    out = {}
    for name, fn in MODELS.items():
        try:
            out[name] = _fold_scores(fn, y, cuts, horizon)["mape"] if cuts else float("nan")
        except ValueError:
            out[name] = float("nan")
    return out


def assess_history(df: pd.DataFrame, commodity: str, market: str,
                   horizon: int = HORIZON_DEFAULT, as_of=None) -> dict:
    """Decide whether one commodity/market has enough trustworthy history to forecast.

    Checks, in order: any data, enough usable daily points (`min_history_points`), enough
    of those days actually observed (not forward-filled, >= MIN_OBSERVED_SHARE) and, when
    `as_of` is given, that the latest price is at most MAX_STALE_DAYS old.
    Returns a dict with ok, code (ok/no_data/too_short/too_many_gaps/stale), message, numbers.
    """
    horizon = _check_horizon(horizon)
    need = min_history_points(horizon)
    s = daily_series(df, commodity, market)
    st = {"commodity": commodity, "market": market, "horizon": horizon, "ok": False,
          "code": "no_data", "message": INSUFFICIENT_HISTORY_MSG, "n_points": len(s),
          "required_points": need, "observed_days": 0, "observed_share": np.nan,
          "last_date": pd.NaT, "history_truncated": False, "age_days": np.nan}
    if s.empty:
        st["message"] += " No price observations were found."
        return st
    sub = df[(df["commodity"] == commodity) & (df["market"] == market)]
    seen = pd.DatetimeIndex(sub["date"].unique())
    st["observed_days"] = int(seen.isin(s.index).sum())
    st["observed_share"] = st["observed_days"] / len(s)
    st["last_date"] = s.index[-1]
    st["history_truncated"] = bool(seen.min() < s.index[0])
    if as_of is not None:
        st["age_days"] = (pd.Timestamp(as_of) - s.index[-1]).days
    if len(s) < need:
        st["code"] = "too_short"
        st["message"] += (f" Found {len(s)} usable daily points; at least {need} are needed for a "
                          f"{horizon}-day forecast.")
        if st["history_truncated"]:
            st["message"] += " History before a gap longer than 7 days was ignored."
    elif st["observed_share"] < MIN_OBSERVED_SHARE:
        st["code"] = "too_many_gaps"
        st["message"] += (f" Only {st['observed_share']:.0%} of days have an observed price "
                          f"(minimum {MIN_OBSERVED_SHARE:.0%}).")
    elif as_of is not None and st["age_days"] > MAX_STALE_DAYS:
        st["code"] = "stale"
        st["message"] += (f" The latest price is {st['age_days']} days old "
                          f"(maximum {MAX_STALE_DAYS}).")
    else:
        st.update(ok=True, code="ok", message="")
    return st


def history_status(clean: pd.DataFrame, horizon: int = HORIZON_DEFAULT, as_of=None) -> pd.DataFrame:
    """`assess_history` for every commodity/market pair, one row each."""
    rows = [assess_history(clean, c, m, horizon, as_of)
            for (c, m) in clean.groupby(["commodity", "market"]).groups]
    return pd.DataFrame(rows)


def forecast_best(series: pd.Series, horizon: int = HORIZON_DEFAULT, folds: int = 4) -> dict:
    """Pick the model with the lowest validation MAE and forecast `horizon` days.

    Raises InsufficientHistoryError (a ValueError) when the series is shorter than
    `min_history_points(horizon)`. Reported metrics come from the held-out newest window
    when one exists (metric_basis="holdout"), otherwise from validation (="validation").
    The uncertainty band is a random-walk heuristic (1.28 x recent daily-change std x
    sqrt(step), roughly an 80% range); it is not calibrated on the back-test errors.
    """
    horizon = _check_horizon(horizon)
    need = min_history_points(horizon)
    if len(series) < need:
        raise InsufficientHistoryError(
            f"{INSUFFICIENT_HISTORY_MSG} Found {len(series)} daily points; at least {need} are "
            f"needed for a {horizon}-day forecast.")
    y = series.to_numpy(dtype=float)
    if not np.isfinite(y).all():
        raise ValueError("series contains missing or non-finite prices")
    ev = evaluate_models(y, horizon, folds)
    ok = ev[ev["eligible"]]
    if ok.empty:
        raise InsufficientHistoryError(INSUFFICIENT_HISTORY_MSG)
    best_row = ok.loc[ok["val_mae"].idxmin()]  # first minimum = simplest model on ties
    best = str(best_row["model"])
    basis = "holdout" if best_row["has_holdout"] else "validation"
    pre = "test_" if basis == "holdout" else "val_"
    yhat = np.maximum(MODELS[best](y, horizon), 0)
    sigma = float(np.std(np.diff(y[-30:])))
    band = 1.28 * sigma * np.sqrt(np.arange(1, horizon + 1))
    dates = pd.date_range(series.index[-1] + pd.Timedelta(days=1), periods=horizon, freq="D")
    fc = pd.DataFrame({"date": dates, "yhat": yhat,
                       "lower": np.maximum(yhat - band, 0), "upper": yhat + band})
    return {"model": best, "horizon": horizon, "n_points": len(y), "metric_basis": basis,
            "mape": float(best_row[pre + "mape"]), "mae": float(best_row[pre + "mae"]),
            "rmse": float(best_row[pre + "rmse"]),
            "scores": dict(zip(ev["model"], ev["val_mape"].astype(float))),
            "evaluation": ev, "forecast": fc, "model_version": MODEL_VERSION}


def advise(last_price: float, predicted_price: float, mape: float) -> dict:
    """Turn a forecast into a simple SELL_NOW / HOLD / WAIT hint."""
    if not last_price > 0:
        raise ValueError("last_price must be a positive number")
    if not np.isfinite(predicted_price):
        raise ValueError("predicted_price must be finite")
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


def forecast_all(clean: pd.DataFrame, horizon: int = HORIZON_DEFAULT, on_result=None,
                 as_of=None):
    """Forecast every commodity/market pair that passes `assess_history`.

    Returns (forecasts, model_scores, facts) DataFrames, each with a `horizon` column
    (forecasts has it last, so the original columns keep their order). Pairs with
    insufficient history are skipped, never guessed; list them with `history_status`.
    `on_result(commodity, market, result, fact)` is called per pair (used for MLflow logging).
    """
    horizon = _check_horizon(horizon)
    fc_rows, score_rows, fact_rows = [], [], []
    for (commodity, market), group in clean.groupby(["commodity", "market"]):
        if not assess_history(group, commodity, market, horizon, as_of)["ok"]:
            continue
        s = daily_series(group, commodity, market)
        res = forecast_best(s, horizon)
        fc = res["forecast"].copy()
        fc.insert(0, "market", market)
        fc.insert(0, "commodity", commodity)
        fc["horizon"] = horizon
        fc_rows.append(fc)
        for r in res["evaluation"].itertuples():
            score_rows.append({
                "commodity": commodity, "market": market, "horizon": horizon, "model": r.model,
                "mape": r.val_mape, "mae": r.val_mae, "rmse": r.val_rmse,
                "test_mae": r.test_mae, "test_rmse": r.test_rmse, "test_mape": r.test_mape,
                "n_val_folds": r.n_val_folds, "eligible": bool(r.eligible),
                "selected": r.model == res["model"]})
        last = float(s.iloc[-1])
        pred = float(res["forecast"]["yhat"].iloc[-1])
        adv = advise(last, pred, res["mape"])
        fact = {"commodity": commodity, "market": market, "last_date": s.index[-1],
                "last_price": last, "predicted_price": pred, "model": res["model"],
                "mape": res["mape"], "action": adv["action"],
                "change_pct": adv["change_pct"], "confidence": adv["confidence"],
                "horizon": horizon, "mae": res["mae"], "rmse": res["rmse"],
                "metric_basis": res["metric_basis"], "n_points": res["n_points"],
                "model_version": MODEL_VERSION}
        fact_rows.append(fact)
        if on_result:
            on_result(commodity, market, res, fact)
    if not fact_rows:
        raise ValueError(f"No commodity/market pair had enough history ({min_history_points(horizon)}+ days)")
    return (pd.concat(fc_rows, ignore_index=True), pd.DataFrame(score_rows),
            pd.DataFrame(fact_rows))


def summarize_model_scores(scores: pd.DataFrame) -> pd.DataFrame:
    """Model comparison table: per horizon and model, mean metrics over eligible pairs.

    `val_*` columns are the validation folds used to select a model, `test_*` the held-out
    newest window. `selected` counts the pairs where the model was chosen. The `pairs`
    column shows how many pairs each average covers (a model can be ineligible on short
    history, so averages are not always over the same pairs).
    """
    ok = scores[scores["eligible"]]
    out = ok.groupby(["horizon", "model"], sort=False).agg(
        pairs=("model", "size"), val_mae=("mae", "mean"), val_rmse=("rmse", "mean"),
        val_mape=("mape", "mean"), test_mae=("test_mae", "mean"),
        test_rmse=("test_rmse", "mean"), test_mape=("test_mape", "mean"),
        selected=("selected", "sum")).reset_index()
    return out.sort_values(["horizon", "val_mae"]).reset_index(drop=True)


# ------------------------------------------------------------- medallion ---
# Canonical crop names match the labels already used by the sample data and tests.
# Keys are lower-case with every non-alphanumeric character removed.
CROP_ALIASES = {
    "cotton": "Cotton",
    "soyabean": "Soyabean", "soybean": "Soyabean", "soyabeen": "Soyabean",
    "tur": "Tur (Arhar)", "arhar": "Tur (Arhar)", "turarhar": "Tur (Arhar)",
    "turarharredgram": "Tur (Arhar)", "arharturredgram": "Tur (Arhar)",
    "arharturredgramwhole": "Tur (Arhar)",
    "gram": "Gram (Chana)", "chana": "Gram (Chana)", "gramchana": "Gram (Chana)",
    "bengalgram": "Gram (Chana)", "bengalgramgramwhole": "Gram (Chana)",
}
MARKET_ALIASES = {"amaravati": "Amravati"}


def _alias_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name).lower())


def standardize_commodity(name: str) -> str:
    """Map a commodity spelling to its canonical name; unknown names are only stripped."""
    return CROP_ALIASES.get(_alias_key(name), str(name).strip())


def standardize_market(name: str) -> str:
    """Collapse whitespace, apply known spelling fixes, otherwise title-case the name."""
    clean = re.sub(r"\s+", " ", str(name)).strip()
    return MARKET_ALIASES.get(_alias_key(clean), clean.title())


def to_bronze(raw: pd.DataFrame, source: str, ingested_at=None,
              is_synthetic: bool = False) -> pd.DataFrame:
    """Bronze layer: raw rows untouched, plus source, ingestion timestamp and synthetic flag."""
    if not source:
        raise ValueError("source is required so every raw row can be traced")
    out = raw.copy()
    out["source"] = source
    out["ingested_at"] = pd.Timestamp.now(tz="UTC") if ingested_at is None else pd.Timestamp(ingested_at)
    out["is_synthetic"] = bool(is_synthetic)
    return out


def to_silver_prices(bronze: pd.DataFrame) -> pd.DataFrame:
    """Silver layer: cleaned, de-duplicated, standardised names and a price-range quality flag.

    `range_ok` is False only when min/max prices exist and contradict the modal price.
    """
    df = normalize_columns(bronze.copy())
    for col in ("commodity", "market"):
        if col not in df.columns:
            raise ValueError(f"Missing required columns: ['{col}']")
    df["commodity_raw"] = df["commodity"].astype(str).str.strip()
    df["commodity"] = df["commodity"].map(standardize_commodity)
    df["market"] = df["market"].map(standardize_market)
    silver = clean_prices(df)
    lo_bad = silver["min_price"].notna() & (silver["min_price"] > silver["modal_price"])
    hi_bad = silver["max_price"].notna() & (silver["max_price"] < silver["modal_price"])
    silver["range_ok"] = ~(lo_bad | hi_bad)
    return silver


def quality_report(bronze: pd.DataFrame, silver: pd.DataFrame, today=None) -> dict:
    """Data-quality summary for a bronze to silver run (shown in notebooks and the API)."""
    n_in, n_out = len(bronze), len(silver)
    if n_out == 0:
        return {"rows_in": n_in, "rows_out": 0, "rows_dropped": n_in, "pct_dropped": 100.0,
                "range_violations": 0, "first_date": None, "last_date": None, "days_stale": None,
                "is_synthetic": None}
    last = silver["date"].max()
    ref = pd.Timestamp.now().normalize() if today is None else pd.Timestamp(today).normalize()
    synth = bool(silver["is_synthetic"].astype(bool).any()) if "is_synthetic" in silver else None
    return {"rows_in": n_in, "rows_out": n_out, "rows_dropped": n_in - n_out,
            "pct_dropped": round((n_in - n_out) / n_in * 100, 2) if n_in else 0.0,
            "range_violations": int((~silver["range_ok"]).sum()) if "range_ok" in silver else 0,
            "first_date": silver["date"].min(), "last_date": last,
            "days_stale": int((ref - last.normalize()).days), "is_synthetic": synth}


def gold_price_analytics(silver: pd.DataFrame) -> pd.DataFrame:
    """Gold layer: latest price and price movement per commodity and market.

    Changes compare with the previous observed day and with the last observation on or
    before 7 / 30 days earlier. They are NaN when no such earlier observation exists.
    """
    rows = []
    for (commodity, market), g in silver.groupby(["commodity", "market"]):
        d = g.groupby("date", as_index=False).agg(
            modal=("modal_price", "mean"), lo=("min_price", "mean"), hi=("max_price", "mean"))
        d = d.sort_values("date").reset_index(drop=True)
        last = d.iloc[-1]

        def pct_vs(days: int) -> float:
            past = d[d["date"] <= last["date"] - pd.Timedelta(days=days)]
            return float((last["modal"] / past["modal"].iloc[-1] - 1) * 100) if len(past) else np.nan

        prev = d["modal"].iloc[-2] if len(d) > 1 else np.nan
        recent = d[d["date"] > last["date"] - pd.Timedelta(days=90)]
        rows.append({
            "commodity": commodity, "market": market, "last_date": last["date"],
            "last_modal": float(last["modal"]), "last_min": float(last["lo"]),
            "last_max": float(last["hi"]),
            "day_change": float(last["modal"] - prev) if not np.isnan(prev) else np.nan,
            "day_change_pct": float((last["modal"] / prev - 1) * 100) if not np.isnan(prev) else np.nan,
            "change_7d_pct": pct_vs(7), "change_30d_pct": pct_vs(30),
            "avg_30d": float(d[d["date"] > last["date"] - pd.Timedelta(days=30)]["modal"].mean()),
            "min_90d": float(recent["modal"].min()), "max_90d": float(recent["modal"].max()),
            "n_days": int(len(d)),
            "is_synthetic": bool(g["is_synthetic"].astype(bool).any()) if "is_synthetic" in g else False,
        })
    return pd.DataFrame(rows)


def gold_mandi_comparison(analytics: pd.DataFrame) -> pd.DataFrame:
    """Rank mandis per commodity by latest modal price (1 = highest) and show the gap to the best."""
    out = analytics[["commodity", "market", "last_date", "last_modal", "day_change_pct",
                     "is_synthetic"]].copy()
    out["rank"] = out.groupby("commodity")["last_modal"].rank(ascending=False, method="min").astype(int)
    best = out.groupby("commodity")["last_modal"].transform("max")
    out["gap_to_best"] = out["last_modal"] - best
    return out.sort_values(["commodity", "rank", "market"]).reset_index(drop=True)
