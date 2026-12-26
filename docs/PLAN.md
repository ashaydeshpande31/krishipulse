# Build plan and status (P4 to P10, UI, audit)

Legend: **DB** = executed on Databricks. **Local** = built and tested here. **Prepared** = written, not run.

| Item | Status | Where | Evidence |
|---|---|---|---|
| P1 to P3 (as in the long spec: API + Gold tables) | **Not applicable.** This repo has no FastAPI and no P1 to P3 tables. The original pipeline (notebooks 01 to 03) covers prices, forecasts and advisories | notebooks/ | DB: 5 Delta tables, MLflow 25 runs, app running |
| P4 Mandi Profit Navigator | Local | app/kplib/finance.py, views/navigator.py | tests/test_finance.py |
| P5 Sell Decision Simulator | Local | kplib/scenarios.py, evaluation.py | tests/test_evaluation_scenarios.py |
| P6 Weather Intelligence | Local, **live API not verified** | kplib/weather.py | tests/test_weather.py (mocked HTTP) |
| P7 Arrival Analytics | Local (no real arrival data) | kplib/arrivals.py, notebooks/04 (Prepared) | tests/test_arrivals.py |
| P8 Farmer Profile | Local | kplib/profile.py | tests/test_profile_alerts.py |
| P9 Assistant and Alerts | Local; webhook untested live; no voice | kplib/assistant.py, alerts.py | tests/test_assistant_quality.py |
| P10 Reliability and security | Local | kplib/quality.py, log.py, scripts/check_secrets.py | tests/test_security_and_jobs.py |
| UI (10 pages, EN/MR, mobile) | Local | app/main.py, views/ | AppTest on all pages in both languages; screenshots at 1280px and 390px |
| Final audit | Done | docs/FINAL_AUDIT.md | |

Design rule: new code lives in new files (`app/kplib/`, `app/views/`), so Bob's edits to `src/kp_core.py`, `tests/test_core.py` and `app/app.py` are not overwritten.
