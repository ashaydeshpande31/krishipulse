# Project Architecture Rules (Non-Obvious Only)
- Core logic must remain pure pandas/numpy (no Spark/Databricks/MLflow imports in `src/kp_core.py`) so it runs in tests, laptops and notebooks identically.
- Data flow is table-based and one-directional: `prices_clean` → `forecasts`/`model_scores`/`forecast_facts` → `advisories` → app. Each notebook fully overwrites its tables.
- Notebook 03 must never fail the pipeline: LLM errors (endpoint, quota, bad JSON) fall back to `template_summary`, recorded in the `generated_by` column.
- The app has a dual data path: SQL warehouse (when `DATABRICKS_WAREHOUSE_ID` set) with automatic fallback to bundled demo CSVs; schema of demo CSVs must match the Delta tables.
- Free Edition constraints: serverless compute only, apps auto-stop after 24h.
