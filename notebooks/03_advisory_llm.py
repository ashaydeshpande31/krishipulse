# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · Farmer-friendly advisories (English + Marathi)
# MAGIC Uses a Databricks Foundation Model to turn each forecast into a short plain-language summary. If the endpoint is unavailable, falls back to a rule-based template so the pipeline never breaks. Writes the Delta table `advisories`.

# COMMAND ----------

import json
import os
import sys

sys.path.append(os.path.abspath("../src"))
from kp_core import template_summary

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "krishipulse")
# Check Serving → Foundation Model endpoints in your workspace and paste a chat model name here.
dbutils.widgets.text("endpoint", "databricks-meta-llama-3-3-70b-instruct")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
ENDPOINT = dbutils.widgets.get("endpoint")

facts = spark.table(f"{CATALOG}.{SCHEMA}.forecast_facts").toPandas()
print(f"{len(facts)} advisories to write (horizons: {sorted(facts['horizon'].unique())})")

# COMMAND ----------

from mlflow.deployments import get_deploy_client

client = get_deploy_client("databricks")

PROMPT = """You help small farmers in Vidarbha, Maharashtra understand mandi price forecasts.
Facts: crop={commodity}, mandi={market}, latest price=Rs {last:,.0f}/quintal,
forecast change over next {horizon} days={change:+.1f}%, suggested action={action}, confidence={conf}.
Write ONE short, simple sentence pair for a farmer. Do not promise profit.
Return ONLY JSON: {{"en": "<English, max 35 words>", "mr": "<Marathi, max 35 words>"}}"""


def llm_summary(row):
    msg = PROMPT.format(commodity=row.commodity, market=row.market, last=row.last_price,
                        change=row.change_pct, action=row.action, conf=row.confidence,
                        horizon=row.horizon)
    resp = client.predict(endpoint=ENDPOINT, inputs={
        "messages": [{"role": "user", "content": msg}], "max_tokens": 300, "temperature": 0.2})
    text = resp["choices"][0]["message"]["content"].strip()
    text = text[text.find("{"): text.rfind("}") + 1]
    data = json.loads(text)
    return data["en"].strip(), data["mr"].strip()


en_list, mr_list, source = [], [], []
for row in facts.itertuples():
    try:
        en, mr = llm_summary(row)
        src = ENDPOINT
    except Exception as e:  # endpoint missing, quota hit, bad JSON ...
        en, mr = template_summary(row.commodity, row.market, row.last_price,
                                  row.change_pct, row.action, horizon=row.horizon)
        src = "template"
    en_list.append(en)
    mr_list.append(mr)
    source.append(src)

facts["summary_en"], facts["summary_mr"], facts["generated_by"] = en_list, mr_list, source
print(facts["generated_by"].value_counts())

# COMMAND ----------

(spark.createDataFrame(facts).write.format("delta").mode("overwrite")
      .option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.advisories"))

# COMMAND ----------

display(facts[["commodity", "market", "action", "confidence", "summary_en", "summary_mr", "generated_by"]])
