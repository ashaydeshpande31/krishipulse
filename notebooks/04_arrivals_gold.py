# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Arrivals Gold tables (Spark)
# MAGIC **Status: prepared, NOT yet executed on Databricks.** Runs only if your raw data has an arrivals column
# MAGIC (`arrivals_qtl`, `arrivals_tonnes` or `arrivals`). The bundled sample data has none, so the notebook stops with a clear message
# MAGIC instead of inventing numbers.
# MAGIC
# MAGIC Output Gold tables: `arrivals_daily` (commodity, market, date, arrivals_qtl, source_file, ingested_at) and `arrivals_weekly`.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "krishipulse")
dbutils.widgets.text("csv_name", "sample_prices.csv")
CATALOG, SCHEMA, CSV = (dbutils.widgets.get(k) for k in ("catalog", "schema", "csv_name"))

import pyspark.sql.functions as F

src = f"/Volumes/{CATALOG}/{SCHEMA}/raw/{CSV}"
raw = spark.read.option("header", True).csv(src)
cols = {c.strip().lower(): c for c in raw.columns}
arr_col = next((cols[k] for k in ("arrivals_qtl", "arrivals_tonnes", "arrivals") if k in cols), None)
if arr_col is None:
    print("This file has no arrivals column, so no arrival tables were created. Nothing was fabricated.")
    dbutils.notebook.exit("no arrivals column")

# COMMAND ----------

factor = 10.0 if arr_col.strip().lower() == "arrivals_tonnes" else 1.0  # 1 tonne = 10 quintals
date_col = next(cols[k] for k in ("arrival_date", "date", "price_date") if k in cols)
daily = (raw.select(F.col(cols.get("commodity", "commodity")).alias("commodity"),
                    F.col(cols.get("market", "market")).alias("market"),
                    F.to_date(F.col(date_col), "dd/MM/yyyy").alias("date"),
                    (F.col(arr_col).cast("double") * factor).alias("arrivals_qtl"))
         .where(F.col("date").isNotNull() & (F.col("arrivals_qtl") >= 0))
         .groupBy("commodity", "market", "date").agg(F.sum("arrivals_qtl").alias("arrivals_qtl"))
         .withColumn("source_file", F.lit(CSV)).withColumn("ingested_at", F.current_timestamp()))
daily.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.arrivals_daily")

weekly = (spark.table(f"{CATALOG}.{SCHEMA}.arrivals_daily")
          .groupBy("commodity", "market", F.date_trunc("week", "date").alias("week"))
          .agg(F.sum("arrivals_qtl").alias("arrivals_qtl"), F.countDistinct("date").alias("reported_days")))
weekly.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.arrivals_weekly")

# COMMAND ----------

display(spark.sql(f"SELECT commodity, COUNT(*) AS days, SUM(arrivals_qtl) AS total_qtl FROM {CATALOG}.{SCHEMA}.arrivals_daily GROUP BY commodity"))
