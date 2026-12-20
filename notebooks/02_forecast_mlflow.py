# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Forecast prices and track experiments with MLflow
# MAGIC For every crop × mandi pair: back-test three models, pick the best, forecast 7 days, and log everything to MLflow. Writes Delta tables `forecasts`, `model_scores` and `forecast_facts`.

# COMMAND ----------

import os
import sys

sys.path.append(os.path.abspath("../src"))
import mlflow
import numpy as np
from kp_core import forecast_all

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "krishipulse")
dbutils.widgets.text("horizon", "7")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
HORIZON = int(dbutils.widgets.get("horizon"))

clean = spark.table(f"{CATALOG}.{SCHEMA}.prices_clean").toPandas()
print(f"Loaded {len(clean):,} rows")

# COMMAND ----------


def log_pair(commodity, market, res, fact):
    """One nested MLflow run per crop/mandi pair."""
    with mlflow.start_run(run_name=f"{commodity} - {market}", nested=True):
        mlflow.log_params({"commodity": commodity, "market": market,
                           "selected_model": res["model"], "horizon_days": HORIZON})
        for name, mape in res["scores"].items():
            if not np.isnan(mape):
                mlflow.log_metric(f"backtest_mape_{name}", mape)
        mlflow.log_metric("selected_mape", fact["mape"])
        mlflow.log_metric("expected_change_pct", fact["change_pct"])


with mlflow.start_run(run_name="krishipulse-forecast-all"):
    mlflow.log_param("horizon_days", HORIZON)
    forecasts, scores, facts = forecast_all(clean, horizon=HORIZON, on_result=log_pair)
    mlflow.log_metric("pairs_forecasted", len(facts))
    mlflow.log_metric("median_selected_mape", float(facts["mape"].median()))

print(f"Forecasted {len(facts)} crop/mandi pairs")

# COMMAND ----------

for name, df in [("forecasts", forecasts), ("model_scores", scores), ("forecast_facts", facts)]:
    (spark.createDataFrame(df).write.format("delta").mode("overwrite")
          .option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.{name}"))
    print(f"Saved {CATALOG}.{SCHEMA}.{name} ({len(df):,} rows)")

# COMMAND ----------

display(spark.sql(f"""
    SELECT model, COUNT(*) AS pairs_won, ROUND(AVG(mape), 2) AS avg_mape_pct
    FROM {CATALOG}.{SCHEMA}.model_scores WHERE selected
    GROUP BY model ORDER BY pairs_won DESC"""))
