"""Chronological back-test of every forecasting model on every crop/mandi series.

Writes docs/MODEL_EVALUATION.md. Uses whichever models exist in kp_core.MODELS (so it reflects the real code).
Usage: python scripts/evaluate_models.py [--horizon 7] [--input data/sample_prices.csv]
"""
import argparse
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "src")]
import kp_core  # noqa: E402
from kplib.evaluation import evaluate_models  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--horizon", type=int, default=7)
    ap.add_argument("--input", default=str(ROOT / "data" / "sample_prices.csv"))
    a = ap.parse_args()
    clean = kp_core.clean_prices(pd.read_csv(a.input))
    rows = []
    for (c, m), _ in clean.groupby(["commodity", "market"]):
        y = kp_core.daily_series(clean, c, m).to_numpy(float)
        if len(y) < 90:
            continue
        ev = evaluate_models(y, kp_core.MODELS, a.horizon)
        best = ev.loc[ev["rmse"].idxmin()]
        naive = ev.loc[ev["model"] == "naive"].iloc[0]
        rows.append({"commodity": c, "market": m, "best_by_rmse": best["model"], "mae": best["mae"], "rmse": best["rmse"],
                     "mape": best["mape"], "naive_rmse": naive["rmse"], "rmse_gain_vs_naive_pct": (1 - best["rmse"] / naive["rmse"]) * 100,
                     "origins": int(best["n_origins"])})
    df = pd.DataFrame(rows).round(2)
    wins = df["best_by_rmse"].value_counts().to_dict()
    stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    md = [f"# Model evaluation (horizon = {a.horizon} days)", "",
          f"Generated {stamp} on `{Path(a.input).name}` (**synthetic sample data**), models: {', '.join(kp_core.MODELS)}.", "",
          "Method: rolling-origin back-test. Each origin trains only on data before it and is scored on the following "
          f"{a.horizon} days (chronological split, no future data in training). Origins are spaced {max(a.horizon, 7)} days apart. "
          "Baseline = naive (last value). MAE/RMSE in rupees per quintal.", "",
          f"Best model by RMSE per series: {wins}", "",
          df.to_markdown(index=False), "",
          "Interpretation: on synthetic data these numbers show the evaluation pipeline works. They are not evidence of real-world forecast skill."]
    (ROOT / "docs" / "MODEL_EVALUATION.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[:9]))
    print(df.describe().loc[["mean", "min", "max"], ["mae", "rmse", "mape", "rmse_gain_vs_naive_pct"]])
