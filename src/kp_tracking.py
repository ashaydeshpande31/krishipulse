"""Experiment tracking for forecast runs: Databricks MLflow, local MLflow, or local JSON.

Kept out of kp_core so the core stays free of MLflow imports. Pass the callback from
`logger.on_result` to `kp_core.forecast_all(..., on_result=...)`.

Three clearly separated backends (also stored as the `tracking_backend` tag/field):
  databricks    MLflow tracking server of a Databricks workspace (notebook / job).
  local-mlflow  MLflow with a local SQLite store under `local_dir` (no credentials needed;
                needs the full `pip install mlflow`, since SQLite uses SQLAlchemy).
  local-json    No MLflow installed: one JSON file per run under `local_dir`.

What is tracked: parameters (horizon, model version, split strategy, ridge settings),
per-pair MAE / RMSE / MAPE for every model on validation and held-out windows, the chosen
model, and the full evaluation table as an artifact. Models here are deterministic
functions, not serialised artifacts, so versions are tracked through `MODEL_VERSION`
(a parameter and tag) rather than through the Model Registry.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

import kp_core

BACKENDS = ("databricks", "local-mlflow", "local-json")
LOCAL_EXPERIMENT = "krishipulse-forecast"


def detect_backend(mlflow_module=None) -> str:
    """Return which of BACKENDS a run would use with the given (optional) mlflow module."""
    if mlflow_module is None:
        return "local-json"
    uri = str(mlflow_module.get_tracking_uri() or "")
    if os.environ.get("DATABRICKS_RUNTIME_VERSION") or uri.startswith("databricks"):
        return "databricks"
    return "local-mlflow"


def _run_params(horizon: int) -> dict:
    return {"horizon_days": horizon, "model_version": kp_core.MODEL_VERSION,
            "models": ",".join(kp_core.MODELS), "selection_metric": "val_mae",
            "split": "rolling-origin, newest window held out as test",
            "min_history_points": kp_core.min_history_points(horizon),
            "ridge_lags": kp_core.RIDGE_LAGS, "ridge_alpha": kp_core.RIDGE_ALPHA}


def _pair_metrics(res: dict, fact: dict) -> dict:
    out = {}
    for r in res["evaluation"].itertuples():
        if r.eligible:
            for k in ("val_mae", "val_rmse", "val_mape", "test_mae", "test_rmse", "test_mape"):
                v = getattr(r, k)
                if not np.isnan(v):
                    out[f"{k}_{r.model}"] = float(v)
    out.update({"selected_mae": fact["mae"], "selected_rmse": fact["rmse"],
                "selected_mape": fact["mape"], "expected_change_pct": fact["change_pct"]})
    return out


class MlflowRunLogger:
    """One parent run per forecast job, one nested run per crop/mandi pair."""

    def __init__(self, mlflow_module, horizon: int, backend: str | None = None,
                 data_is_synthetic: bool | None = None):
        self.mlflow, self.horizon = mlflow_module, horizon
        self.backend = backend or detect_backend(mlflow_module)
        self.synthetic = data_is_synthetic

    def __enter__(self):
        m = self.mlflow
        m.start_run(run_name=f"krishipulse-forecast-h{self.horizon}")
        m.log_params(_run_params(self.horizon))
        tags = {"tracking_backend": self.backend, "model_version": kp_core.MODEL_VERSION}
        if self.synthetic is not None:
            tags["data_is_synthetic"] = str(self.synthetic).lower()
        m.set_tags(tags)
        return self

    def on_result(self, commodity, market, res, fact):
        m = self.mlflow
        with m.start_run(run_name=f"{commodity} - {market}", nested=True):
            m.log_params({"commodity": commodity, "market": market, "horizon_days": self.horizon,
                          "selected_model": res["model"], "metric_basis": res["metric_basis"],
                          "n_points": res["n_points"]})
            m.log_metrics(_pair_metrics(res, fact))
            m.set_tags({"tracking_backend": self.backend})

    def finish(self, scores: pd.DataFrame, facts: pd.DataFrame):
        m = self.mlflow
        m.log_metrics({"pairs_forecasted": float(len(facts)),
                       "mean_selected_mae": float(facts["mae"].mean()),
                       "mean_selected_rmse": float(facts["rmse"].mean())})
        summary = kp_core.summarize_model_scores(scores)
        m.log_text(summary.to_csv(index=False), f"model_comparison_h{self.horizon}.csv")
        m.log_text(scores.to_csv(index=False), f"model_scores_h{self.horizon}.csv")

    def __exit__(self, *exc):
        self.mlflow.end_run()
        return False


class JsonRunLogger:
    """MLflow-free fallback: writes one JSON record per run (local development only)."""

    backend = "local-json"

    def __init__(self, horizon: int, local_dir: str | Path = "mlruns_local",
                 data_is_synthetic: bool | None = None):
        self.horizon, self.dir = horizon, Path(local_dir)
        self.record = {"tracking_backend": self.backend, "params": _run_params(horizon),
                       "data_is_synthetic": data_is_synthetic, "pairs": [], "summary": {}}
        self.path: Path | None = None

    def __enter__(self):
        stamp = pd.Timestamp.now().strftime("%Y%m%d-%H%M%S")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / f"run-{stamp}-h{self.horizon}.json"
        return self

    def on_result(self, commodity, market, res, fact):
        self.record["pairs"].append({
            "commodity": commodity, "market": market, "selected_model": res["model"],
            "metric_basis": res["metric_basis"], "n_points": res["n_points"],
            "metrics": _pair_metrics(res, fact)})

    def finish(self, scores: pd.DataFrame, facts: pd.DataFrame):
        self.record["summary"] = {
            "pairs_forecasted": int(len(facts)),
            "mean_selected_mae": float(facts["mae"].mean()),
            "mean_selected_rmse": float(facts["rmse"].mean()),
            "model_comparison": json.loads(
                kp_core.summarize_model_scores(scores).to_json(orient="records"))}

    def __exit__(self, *exc):
        if self.path is not None:
            self.path.write_text(json.dumps(self.record, indent=2, default=str), encoding="utf-8")
        return False


def make_logger(horizon: int, mlflow_module=None, local_dir: str | Path = "mlruns_local",
                data_is_synthetic: bool | None = None):
    """Pick the logger: given mlflow module (Databricks or local) or the JSON fallback.

    For a non-Databricks mlflow module, runs are stored in a SQLite database under
    `local_dir`, so nothing is sent anywhere and no credentials are needed.
    """
    if mlflow_module is None:
        return JsonRunLogger(horizon, local_dir, data_is_synthetic)
    if detect_backend(mlflow_module) == "local-mlflow":
        root = Path(local_dir).resolve()
        root.mkdir(parents=True, exist_ok=True)
        mlflow_module.set_tracking_uri(f"sqlite:///{(root / 'mlflow.db').as_posix()}")
        if mlflow_module.get_experiment_by_name(LOCAL_EXPERIMENT) is None:
            mlflow_module.create_experiment(
                LOCAL_EXPERIMENT, artifact_location=(root / "artifacts").as_uri())
        mlflow_module.set_experiment(LOCAL_EXPERIMENT)
    return MlflowRunLogger(mlflow_module, horizon, data_is_synthetic=data_is_synthetic)
