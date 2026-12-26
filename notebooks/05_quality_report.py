# Databricks notebook source
# MAGIC %md
# MAGIC # 05 · Data-quality report
# MAGIC **Status: prepared, NOT yet executed on Databricks.** The same checks were run locally (see `docs/DATA_QUALITY.md`).
# MAGIC Reads `prices_clean`, `forecasts`, `advisories`, runs `kplib.quality` and stores the result in the Delta table `data_quality_runs`.

# COMMAND ----------

import os
import sys

sys.path.append(os.path.abspath("../app"))
sys.path.append(os.path.abspath("../src"))
import pandas as pd
from kplib import quality as Q

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "krishipulse")
CATALOG, SCHEMA = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
t = f"{CATALOG}.{SCHEMA}"

clean = spark.table(f"{t}.prices_clean").toPandas()
adv = spark.table(f"{t}.advisories").toPandas()
fc = spark.table(f"{t}.forecasts").toPandas()
run_ts = pd.Timestamp.utcnow().isoformat()

reports = [Q.validate_prices(clean, set(clean["commodity"]), set(clean["market"]), ingested_at=run_ts), Q.validate_gold(adv, fc)]
rows = [{"run_at": run_ts, "report": r.title, "check": n, "status": s, "detail": d} for r in reports for n, s, d in r.checks]
out = spark.createDataFrame(pd.DataFrame(rows))
out.write.format("delta").mode("append").saveAsTable(f"{t}.data_quality_runs")
display(out)
assert all(r.passed for r in reports), "Data-quality checks failed. See data_quality_runs."
