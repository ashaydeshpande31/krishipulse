"""Chronological (rolling-origin) model evaluation and empirical uncertainty bands.

Every forecast origin t only uses y[:t] and is scored on y[t:t+h] (later data): no leakage.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_TRAIN = 60


def _origins(n: int, horizon: int, min_train: int, step: int):
    return list(range(min_train, n - horizon + 1, step))


def rolling_errors(y, model_fn, horizon: int, min_train: int = MIN_TRAIN, step: int | None = None):
    y = np.asarray(y, dtype=float)
    step = step or max(horizon, 7)
    abs_err, sq_err, pct_err, end_pct = [], [], [], []
    origins = _origins(len(y), horizon, min_train, step)
    for t in origins:
        pred = np.asarray(model_fn(y[:t], horizon), dtype=float)
        act = y[t:t + horizon]
        e = pred - act
        abs_err.extend(np.abs(e))
        sq_err.extend(e ** 2)
        pct_err.extend(np.abs(e) / act * 100)
        end_pct.append((act[-1] - pred[-1]) / pred[-1] * 100)  # actual = pred * (1 + err/100)
    return {"n_origins": len(origins), "mae": float(np.mean(abs_err)) if abs_err else float("nan"),
            "rmse": float(np.sqrt(np.mean(sq_err))) if sq_err else float("nan"),
            "mape": float(np.mean(pct_err)) if pct_err else float("nan"),
            "end_pct_errors": np.array(end_pct)}


def evaluate_models(y, models: dict, horizon: int = 7, min_train: int = MIN_TRAIN,
                    min_origins: int = 3) -> pd.DataFrame:
    """MAE / RMSE / MAPE per model. `beats_naive` compares RMSE with the naive baseline."""
    rows = []
    for name, fn in models.items():
        r = rolling_errors(y, fn, horizon, min_train)
        rows.append({"model": name, "mae": r["mae"], "rmse": r["rmse"], "mape": r["mape"],
                     "n_origins": r["n_origins"]})
    df = pd.DataFrame(rows)
    df["sufficient_data"] = df["n_origins"] >= min_origins
    base = df.loc[df["model"] == "naive", "rmse"]
    df["beats_naive"] = (df["rmse"] < base.iloc[0]) if len(base) and not np.isnan(base.iloc[0]) else None
    return df


def empirical_band(y, model_fn, horizon: int, quantiles=(0.10, 0.90), min_samples: int = 20,
                   min_train: int = MIN_TRAIN) -> dict:
    """80% empirical interval from out-of-sample errors at the end of the horizon.

    Only reported when there are enough non-overlapping back-test samples.
    """
    r = rolling_errors(y, model_fn, horizon, min_train)
    errs = r["end_pct_errors"]
    if len(errs) < min_samples:
        return {"supported": False, "n": int(len(errs)), "lo_pct": None, "hi_pct": None,
                "reason": f"only {len(errs)} back-test samples (need {min_samples})"}
    lo, hi = np.quantile(errs, quantiles)
    return {"supported": True, "n": int(len(errs)), "lo_pct": float(lo), "hi_pct": float(hi), "reason": ""}
