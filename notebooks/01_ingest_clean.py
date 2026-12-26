# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Ingest (bronze) and clean (silver) mandi prices
# MAGIC Reads the raw price CSV from a Unity Catalog volume and writes:
# MAGIC - `bronze_prices`: raw rows + `source`, `ingested_at`, `is_synthetic`
# MAGIC - `silver_prices`: cleaned, de-duplicated, standardised crop/mandi names, `range_ok` quality flag
# MAGIC - `prices_clean`: view over `silver_prices` (kept so notebook 02 and the app keep working)
# MAGIC
# MAGIC **Before running:** upload your CSV (Agmarknet export or `data/sample_prices.csv`) to the volume `/Volumes/<catalog>/<schema>/raw/`.
# MAGIC Set `synthetic` to `true` for `sample_prices.csv`. Never mark synthetic data as real.

# COMMAND ----------

import os
import sys

sys.path.append(os.path.abspath("../src"))
import pandas as pd
from kp_core import quality_report, to_bronze, to_silver_prices

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "krishipulse")
dbutils.widgets.text("csv_name", "sample_prices.csv")
dbutils.widgets.text("source", "sample_prices.csv (synthetic)")
dbutils.widgets.dropdown("synthetic", "true", ["true", "false"])
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
CSV = dbutils.widgets.get("csv_name")
SOURCE = dbutils.widgets.get("source")
SYNTHETIC = dbutils.widgets.get("synthetic") == "true"

# COMMAND ----------

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw")
path = f"/Volumes/{CATALOG}/{SCHEMA}/raw/{CSV}"
raw = pd.read_csv(path)
print(f"Raw rows: {len(raw):,}")

# COMMAND ----------

bronze = to_bronze(raw, source=SOURCE, is_synthetic=SYNTHETIC)
silver = to_silver_prices(bronze)
print(quality_report(bronze, silver))


def save(df, name):
    (spark.createDataFrame(df).write.format("delta").mode("overwrite")
          .option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.{name}"))


save(bronze.astype({c: str for c in raw.columns}), "bronze_prices")  # raw values kept as text
save(silver, "silver_prices")
spark.sql(f"CREATE OR REPLACE VIEW {CATALOG}.{SCHEMA}.prices_clean AS "
          f"SELECT * FROM {CATALOG}.{SCHEMA}.silver_prices")

# COMMAND ----------

display(spark.sql(f"""
    SELECT commodity, market, COUNT(*) AS days, MIN(date) AS first_day, MAX(date) AS last_day,
           ROUND(AVG(modal_price)) AS avg_modal_price, SUM(CAST(NOT range_ok AS INT)) AS range_violations,
           MAX(is_synthetic) AS is_synthetic
    FROM {CATALOG}.{SCHEMA}.silver_prices
    GROUP BY commodity, market ORDER BY commodity, market"""))
