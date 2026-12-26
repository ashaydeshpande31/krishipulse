import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import kp_core  # noqa: E402
import kp_tracking  # noqa: E402
from generate_sample_data import build  # noqa: E402


@pytest.fixture(scope="module")
def small_clean():
    full = kp_core.clean_prices(build("2026-12-19", days=150))
    keep = full[full["commodity"].isin(["Cotton"]) & full["market"].isin(["Akola", "Amravati"])]
    return keep.reset_index(drop=True)


class FakeMlflow:
    """Records calls so the logger can be tested without MLflow or Databricks."""

    def __init__(self, uri="file:./local"):
        self.uri, self.calls = uri, []

    def get_tracking_uri(self):
        return self.uri

    def set_tracking_uri(self, uri):
        self.uri = uri

    def get_experiment_by_name(self, name):
        return object()

    def set_experiment(self, name):
        self.calls.append(("set_experiment", name))

    def start_run(self, run_name=None, nested=False):
        self.calls.append(("start_run", run_name, nested))
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.calls.append(("end_nested",))

    def end_run(self):
        self.calls.append(("end_run",))

    def log_params(self, d):
        self.calls.append(("params", dict(d)))

    def log_metrics(self, d):
        self.calls.append(("metrics", dict(d)))

    def set_tags(self, d):
        self.calls.append(("tags", dict(d)))

    def log_text(self, text, name):
        self.calls.append(("text", name, text))

    def of(self, kind):
        return [c for c in self.calls if c[0] == kind]


def test_detect_backend(monkeypatch):
    monkeypatch.delenv("DATABRICKS_RUNTIME_VERSION", raising=False)
    assert kp_tracking.detect_backend(None) == "local-json"
    assert kp_tracking.detect_backend(FakeMlflow("file:./x")) == "local-mlflow"
    assert kp_tracking.detect_backend(FakeMlflow("databricks")) == "databricks"
    monkeypatch.setenv("DATABRICKS_RUNTIME_VERSION", "15.4")
    assert kp_tracking.detect_backend(FakeMlflow("file:./x")) == "databricks"


def test_mlflow_logger_records_mae_rmse_params_and_version(small_clean, tmp_path, monkeypatch):
    monkeypatch.delenv("DATABRICKS_RUNTIME_VERSION", raising=False)
    fake = FakeMlflow("databricks")                      # pretend we are on Databricks
    with kp_tracking.make_logger(7, fake, tmp_path, data_is_synthetic=True) as logger:
        _, scores, facts = kp_core.forecast_all(small_clean, 7, on_result=logger.on_result)
        logger.finish(scores, facts)
    runs = fake.of("start_run")
    assert runs[0] == ("start_run", "krishipulse-forecast-h7", False)
    assert [r[2] for r in runs[1:]] == [True] * len(facts)          # one nested run per pair
    assert fake.of("end_run")
    parent_params = fake.of("params")[0][1]
    assert parent_params["model_version"] == kp_core.MODEL_VERSION
    assert parent_params["horizon_days"] == 7
    assert fake.of("tags")[0][1]["tracking_backend"] == "databricks"
    assert fake.of("tags")[0][1]["data_is_synthetic"] == "true"
    pair_metrics = fake.of("metrics")[0][1]
    assert {"selected_mae", "selected_rmse", "val_mae_naive", "test_rmse_naive"} <= set(pair_metrics)
    texts = {c[1] for c in fake.of("text")}
    assert texts == {"model_comparison_h7.csv", "model_scores_h7.csv"}


def test_local_mlflow_uses_local_store_not_databricks(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABRICKS_RUNTIME_VERSION", raising=False)
    fake = FakeMlflow("file:./elsewhere")
    logger = kp_tracking.make_logger(14, fake, tmp_path)
    assert logger.backend == "local-mlflow"
    assert fake.uri.startswith("sqlite:///") and tmp_path.resolve().as_posix() in fake.uri


def test_json_logger_works_without_mlflow(small_clean, tmp_path):
    with kp_tracking.make_logger(14, None, tmp_path, data_is_synthetic=True) as logger:
        _, scores, facts = kp_core.forecast_all(small_clean, 14, on_result=logger.on_result)
        logger.finish(scores, facts)
    files = list(tmp_path.glob("run-*-h14.json"))
    assert len(files) == 1
    rec = json.loads(files[0].read_text(encoding="utf-8"))
    assert rec["tracking_backend"] == "local-json" and rec["params"]["horizon_days"] == 14
    assert rec["params"]["model_version"] == kp_core.MODEL_VERSION
    assert len(rec["pairs"]) == len(facts) and rec["summary"]["pairs_forecasted"] == len(facts)
    assert {"val_mae_naive", "selected_rmse"} <= set(rec["pairs"][0]["metrics"])
    assert rec["summary"]["mean_selected_mae"] == pytest.approx(facts["mae"].mean())


def test_real_local_mlflow_roundtrip(small_clean, tmp_path):
    mlflow = pytest.importorskip("mlflow")
    pytest.importorskip("sqlalchemy")
    pytest.importorskip("alembic")
    with kp_tracking.make_logger(7, mlflow, tmp_path) as logger:
        _, scores, facts = kp_core.forecast_all(small_clean, 7, on_result=logger.on_result)
        logger.finish(scores, facts)
    runs = mlflow.search_runs(experiment_names=[kp_tracking.LOCAL_EXPERIMENT],
                              output_format="pandas")
    assert len(runs) == 1 + len(facts)
    parent = runs[runs["tags.mlflow.parentRunId"].isna()].iloc[0]
    assert parent["tags.tracking_backend"] == "local-mlflow"
    assert parent["metrics.mean_selected_mae"] == pytest.approx(facts["mae"].mean())


def test_summarize_model_scores(small_clean):
    _, scores, facts = kp_core.forecast_all(small_clean, 7)
    summ = kp_core.summarize_model_scores(scores)
    assert isinstance(summ, pd.DataFrame)
    assert set(summ["model"]) == set(kp_core.MODELS)
    assert summ["selected"].sum() == len(facts)
    assert summ["val_mae"].is_monotonic_increasing
    naive = scores[scores["model"] == "naive"]["mae"].mean()
    assert summ.set_index("model").loc["naive", "val_mae"] == pytest.approx(naive)
