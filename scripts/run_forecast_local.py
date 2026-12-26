"""Run the forecast pipeline locally with experiment tracking (no Databricks needed).

Usage:  python scripts/run_forecast_local.py [--input data/sample_prices.csv] [--horizon 7]
        [--synthetic true]

Tracking goes to `mlruns_local/`: MLflow file store when `mlflow` is installed
(tracking_backend = local-mlflow), otherwise one JSON file per run (local-json).
Databricks MLflow is only used by notebook 02 inside a workspace (tracking_backend = databricks).
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from kp_core import clean_prices, forecast_all  # noqa: E402
from kp_tracking import make_logger  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "data" / "sample_prices.csv"))
    ap.add_argument("--horizon", type=int, default=7)
    ap.add_argument("--synthetic", default="true", choices=["true", "false"])
    ap.add_argument("--local-dir", default=str(ROOT / "mlruns_local"))
    args = ap.parse_args()

    try:
        import mlflow
    except ImportError:
        mlflow = None

    clean = clean_prices(pd.read_csv(args.input))
    with make_logger(args.horizon, mlflow, args.local_dir, args.synthetic == "true") as logger:
        forecasts, scores, facts = forecast_all(clean, args.horizon, on_result=logger.on_result)
        logger.finish(scores, facts)
    print(f"tracking_backend={logger.backend}  pairs={len(facts)}  "
          f"mean held-out MAE={facts['mae'].mean():,.2f}  RMSE={facts['rmse'].mean():,.2f}")
    print(f"Tracking data written under {args.local_dir}")
