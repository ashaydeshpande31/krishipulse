# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Forecast prices and track experiments with MLflow
# MAGIC For every crop × mandi pair and for both horizons (7 and 14 days): evaluate six models on chronological folds (newest window held out), pick the best by validation MAE, and log MAE / RMSE / MAPE, parameters and the model version to **Databricks MLflow**. Pairs without enough history are skipped and listed in `forecast_status`; nothing is guessed.
# MAGIC
# MAGIC Writes Delta tables `forecasts`, `model_scores`, `forecast_facts` and `forecast_status`, each with a `horizon` column.

# COMMAND ----------

import os
import sys

sys.path.append(os.path.abspath("../src"))
import mlflow
import pandas as pd
from kp_core import MODEL_VERSION, forecast_all, history_status, summarize_model_scores
from kp_tracking import make_logger

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "krishipulse")
dbutils.widgets.text("horizons", "7,14")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
HORIZONS = [int(h) for h in dbutils.widgets.get("horizons").split(",")]

clean = spark.table(f"{CATALOG}.{SCHEMA}.prices_clean").toPandas()
synthetic = bool(clean["is_synthetic"].astype(bool).any()) if "is_synthetic" in clean else None
print(f"Loaded {len(clean):,} rows | model version {MODEL_VERSION} | synthetic data: {synthetic}")

# COMMAND ----------

all_fc, all_scores, all_facts, all_status = [], [], [], []
for h in HORIZONS:
    # Inside Databricks the logger detects the workspace and tags runs tracking_backend=databricks.
    with make_logger(h, mlflow, data_is_synthetic=synthetic) as logger:
        fc, scores, facts = forecast_all(clean, horizon=h, on_result=logger.on_result)
        logger.finish(scores, facts)
    all_fc.append(fc)
    all_scores.append(scores)
    all_facts.append(facts)
    all_status.append(history_status(clean, horizon=h))
    print(f"horizon {h}: forecasted {len(facts)} pairs (tracking backend: {logger.backend})")

# COMMAND ----------

tables = {"forecasts": pd.concat(all_fc, ignore_index=True),
          "model_scores": pd.concat(all_scores, ignore_index=True),
          "forecast_facts": pd.concat(all_facts, ignore_index=True),
          "forecast_status": pd.concat(all_status, ignore_index=True)}
for name, df in tables.items():
    (spark.createDataFrame(df).write.format("delta").mode("overwrite")
          .option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.{name}"))
    print(f"Saved {CATALOG}.{SCHEMA}.{name} ({len(df):,} rows)")

# COMMAND ----------

# Model comparison: validation = used to choose the model, test = newest window held out.
display(spark.createDataFrame(summarize_model_scores(tables["model_scores"])))

# COMMAND ----------

# Pairs that were NOT forecast, with the reason shown to users.
display(spark.createDataFrame(tables["forecast_status"].query("not ok")[
    ["commodity", "market", "horizon", "code", "message", "n_points", "required_points"]]))
