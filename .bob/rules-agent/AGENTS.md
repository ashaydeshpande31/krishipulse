# Project Coding Rules (Non-Obvious Only)
- Put new logic in `src/kp_core.py`, not in notebooks or `app/app.py`; notebooks must stay thin and Databricks-free-testable.
- New forecasting models: add to the `MODELS` dict in `src/kp_core.py`; `test_backtest_handles_short_history` asserts the exact set of model names, so update it.
- `forecast_all(..., on_result=cb)` is the only hook for MLflow logging (`cb(commodity, market, res, fact)`); don't import mlflow in `kp_core`.
- After changing core logic, run `python -m pytest -q tests` and then `python scripts/build_demo_assets.py` so the committed `app/demo_*.csv` stay in sync.
- Tests import via `sys.path` hacks (no package install); put new tests in `tests/` and reuse the module-scoped `clean` fixture.
