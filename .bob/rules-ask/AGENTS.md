# Project Documentation Rules (Non-Obvious Only)
- `src/kp_core.py` is the single source of truth for cleaning, models, advice and bilingual templates; `README.md` summarizes it but the code wins.
- `notebooks/*.py` are Databricks notebooks stored as plain .py (`# MAGIC` = markdown cells); they only run on Databricks.
- `app/demo_*.csv` are generated artifacts (from `scripts/build_demo_assets.py`), not hand-written data.
- `data/sample_prices.csv` is synthetic; `docs/BOB_USAGE.md` is a fill-in template for the hackathon write-up, not technical docs.
- Action labels: WAIT = price expected to rise, SELL_NOW = expected to fall, HOLD = within ±2%.
