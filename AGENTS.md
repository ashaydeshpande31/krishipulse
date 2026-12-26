# AGENTS.md

This file provides guidance to agents when working with code in this repository.

## Commands
- Install: `pip install -r requirements-dev.txt` (app/Databricks deps are separate in `app/requirements.txt`)
- Test all: `python -m pytest -q tests`
- Single test: `python -m pytest -q tests/test_core.py::test_advice_thresholds` (add `-k "name"` for params)
- Regenerate synthetic data: `python scripts/generate_sample_data.py` → `data/sample_prices.csv`
- Regenerate demo CSVs: `python scripts/build_demo_assets.py` → `app/demo_*.csv` (committed; re-run after ANY change to `src/kp_core.py` forecasting/advice/summary logic)
- Run app locally: `cd app && streamlit run app.py` (must run from `app/`; no `DATABRICKS_WAREHOUSE_ID` → uses demo CSVs)
- No linter/formatter config exists; notebooks cannot be run locally (need `dbutils`/`spark`).

## Architecture
- All logic lives in `src/kp_core.py` (pure pandas/numpy, no Databricks imports). Notebooks in `notebooks/` and `scripts/` are thin wrappers around it; keep it that way so tests/laptop/Databricks behave identically.
- Entry points are NOT packages: `src/` is added via `sys.path` (`sys.path.append(os.path.abspath("../src"))` in notebooks, `sys.path.insert(0, ROOT/"src")` in scripts/tests). Don't convert to a package or change those relative paths.
- Notebooks are Databricks source format (`# Databricks notebook source`, `# COMMAND ----------`, `# MAGIC %md`). Preserve these markers.
- Pipeline order: 01 → `prices_clean`; 02 → `forecasts`, `model_scores`, `forecast_facts`; 03 → `advisories`; the app reads `prices_clean`, `forecasts`, `advisories`. Delta writes use `overwrite` + `overwriteSchema`.

## Gotchas
- Action codes `WAIT` / `SELL_NOW` / `HOLD` (from `advise()`) are keys in the app's `TEXT` dict (`app/app.py`, both languages) and in `template_summary()`. Adding/renaming one requires updating all three plus notebook 03's prompt. Note WAIT = price expected to RISE, SELL_NOW = expected to FALL (±2% thresholds).
- Min history differs: `forecast_best` needs 30 daily points, `forecast_all` skips pairs under 60, `backtest` stops folds when cut < 30.
- "7 days" is hardcoded in the app's labels and notebook 03 prompt, though `horizon` is a parameter elsewhere.
- Dates are parsed with `dayfirst=True` (Agmarknet DD/MM/YYYY); new header spellings go in `COLUMN_ALIASES`.
- Tests depend on `scripts/generate_sample_data.py::build("2026-12-19", days=400)` (seed 42) and its crop/market names (e.g. "Soyabean", "Akola", "Amravati"); changing them breaks tests.
- Commodity names stay in English even in Marathi text (asserted in `test_template_summary_has_marathi`).
- Sample data is synthetic; never present it as real prices. Output must keep the "not financial advice" disclaimer (EN + MR).
- `app.py` falls back to demo CSVs on any Delta read error and shows a warning; keep this fallback.

## Style (observed)
- `from __future__ import annotations` in `src/`; type hints on public functions; private model helpers prefixed `_`.
- Import order: stdlib, third-party, local; `# noqa: E402` on imports after `sys.path` edits.
- Double quotes, ~100-char lines, short docstrings on every function; errors are `ValueError` with a descriptive message.
