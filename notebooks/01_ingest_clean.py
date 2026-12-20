# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Ingest and clean mandi prices
# MAGIC Reads the raw price CSV from a Unity Catalog volume, cleans it with `kp_core`, and writes the Delta table `prices_clean`.
# MAGIC
# MAGIC **Before running:** upload your CSV (Agmarknet export or `data/sample_prices.csv`) to the volume `/Volumes/<catalog>/<schema>/raw/` (Catalog → your schema → Volumes → raw → Upload).

# COMMAND ----------

import os
import sys

sys.path.append(os.path.abspath("../src"))
import pandas as pd
from kp_core import clean_prices

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "krishipulse")
dbutils.widgets.text("csv_name", "sample_prices.csv")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
CSV = dbutils.widgets.get("csv_name")

# COMMAND ----------

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw")
path = f"/Volumes/{CATALOG}/{SCHEMA}/raw/{CSV}"
raw = pd.read_csv(path)
print(f"Raw rows: {len(raw):,}")

# COMMAND ----------

clean = clean_prices(raw)
print(f"Clean rows: {len(clean):,}  |  dropped: {len(raw) - len(clean):,}")

(spark.createDataFrame(clean)
      .write.format("delta").mode("overwrite").option("overwriteSchema", "true")
      .saveAsTable(f"{CATALOG}.{SCHEMA}.prices_clean"))

# COMMAND ----------

display(spark.sql(f"""
    SELECT commodity, market, COUNT(*) AS days, MIN(date) AS first_day, MAX(date) AS last_day,
           ROUND(AVG(modal_price)) AS avg_modal_price
    FROM {CATALOG}.{SCHEMA}.prices_clean
    GROUP BY commodity, market ORDER BY commodity, market"""))
