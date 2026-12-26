# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Gold price analytics
# MAGIC Builds farmer-facing analytics from `silver_prices`: latest price, daily / 7-day / 30-day change, 90-day range, and a per-crop mandi ranking. Writes `gold_price_analytics` and `gold_mandi_comparison`.
# MAGIC Changes are left empty (NULL) when there is no earlier observation to compare with.

# COMMAND ----------

import os
import sys

sys.path.append(os.path.abspath("../src"))
from kp_core import gold_mandi_comparison, gold_price_analytics

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "krishipulse")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

silver = spark.table(f"{CATALOG}.{SCHEMA}.silver_prices").toPandas()
print(f"Loaded {len(silver):,} silver rows")

# COMMAND ----------

analytics = gold_price_analytics(silver)
comparison = gold_mandi_comparison(analytics)
for name, df in [("gold_price_analytics", analytics), ("gold_mandi_comparison", comparison)]:
    (spark.createDataFrame(df).write.format("delta").mode("overwrite")
          .option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.{name}"))
    print(f"Saved {CATALOG}.{SCHEMA}.{name} ({len(df):,} rows)")

# COMMAND ----------

display(spark.table(f"{CATALOG}.{SCHEMA}.gold_mandi_comparison").orderBy("commodity", "rank"))
