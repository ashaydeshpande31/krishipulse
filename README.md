# 🌾 KrishiPulse

**Mandi price forecasts, net-money comparison and a WhatsApp assistant for farmers in the Amravati region, in English and Marathi.**
Built on **Databricks** and developed with **IBM Bob** for the Databricks User Group Amravati *Open Source Challenge*.

![license](https://img.shields.io/badge/license-MIT-green) ![tests](https://img.shields.io/badge/tests-410%20passing-brightgreen) ![data](https://img.shields.io/badge/demo%20data-synthetic%20%26%20labelled-yellow)

![KrishiPulse dashboard](docs/screenshots/kp-dashboard.png)

## At a glance (for reviewers)

| Challenge requirement | Where to look |
|---|---|
| **Databricks technology** | Unity Catalog Delta tables, MLflow (nested runs per crop × mandi), Foundation Model API, SQL warehouse and a **Databricks App** (`app/app.yaml`). Details in [How it works](#how-it-works). |
| **IBM Bob used actively** | [`docs/BOB_USAGE.md`](docs/BOB_USAGE.md) says exactly what Bob built and what was built with other tools, with screenshots. |
| **Setup instructions** | [Quick start](#quick-start-local-no-databricks-needed) (a few commands) and [Run on Databricks](#run-on-databricks-free-edition). |
| **Working demo** | Live Databricks App (link in the submission) or run locally with `python -m streamlit run app/main.py`. |
| **MIT licence, public repo** | [`LICENSE`](LICENSE). |

**What it does:** 11 pages: dashboard, mandi prices, 7/14-day price forecast with an uncertainty band, mandi profit navigator (unknown costs stay *unknown*, never zero), sell-decision simulator, weather, arrivals, farmer profile, AI assistant, alerts, and a WhatsApp assistant.

**Honest by design:** the bundled prices are **synthetic and labelled as such** on every page. Forecasts are estimates, never guarantees, and the app shows how the model compares with a naive baseline.

| Price forecast | Mandi profit navigator (Marathi) | Phone |
|---|---|---|
| ![forecast](docs/screenshots/kp-forecast.png) | ![navigator in Marathi](docs/screenshots/kp-navigator-marathi.png) | ![phone](docs/screenshots/kp-mobile-simulator.png) |

### 📲 The WhatsApp AI agent (our main feature)

A farmer does not need to open an app. They just message KrishiPulse on WhatsApp, in **English or Marathi**, and the agent replies like a helpful mandi expert:

| The farmer sends | The agent replies with |
|---|---|
| `cotton price akola` | Latest modal price, 7-day estimate and a plain suggestion (wait / hold / sell soon) |
| `best mandi for soybean` | Mandis ranked by price, with nearby comparison |
| `sell today or wait cotton akola` | Sell-now vs wait comparison with a range, and what costs are still unknown |
| `cotton price chart akola` | A **price chart image** (30 days, with the 7-day estimate) |
| `cotton pdf` | A one-page **PDF report**: key numbers, 60-day chart of all mandis, table and a "please note" block |
| `full report cotton akola` | Everything in one message: price, forecast, suggestion, mandi comparison |
| A **photo** (leaf, pest, rate board, receipt) | What is visible, possible causes, and a "see your Krishi officer" note. It reads rate boards as written and gives no pesticide doses |
| A **PDF** (rate list, notice, scheme) | The 3 to 5 most useful points |
| `when should I sow groundnut` | A short general answer, labelled as AI guidance and not mandi data |
| `कापूस अकोला भाव`, `कापूस pdf` | The same in Marathi |
| `alerts`, `summary`, `profile`, `language`, `stop` | Price alerts, a daily summary, saved crops and mandis, language switch, unsubscribe |

It also understands typos, remembers the last crop and mandi you named for 30 minutes (ask `price akola`, it asks "Which crop?", reply `cotton` and it answers), says so when it does not know a place, and gives a helpful menu when it cannot understand.

**Safe by design:** it protects the free messaging allowance (a daily cap, then it queues instead of sending), shows phone numbers only masked, never writes photos or PDFs to disk, and every price reply says the data is synthetic. Prices, forecasts and sell/wait answers always come from KrishiPulse data, never from the AI model.

**Run it yourself (2 commands).** A Databricks App cannot hold a WhatsApp link, so the hosted demo shows a simulation and the real agent runs on your computer. Python 3.10+ and [Node.js 18+](https://nodejs.org) are needed:

```
python -m pip install -r requirements-whatsapp.txt
python scripts/run_whatsapp.py --app
```

Open http://127.0.0.1:3001, scan the QR with a **spare** WhatsApp number (WhatsApp > Linked devices), approve your own number on the page, and send the messages in the table above. Photo/PDF reading and open farming questions need one optional key (`GEMINI_API_KEY`, see [docs/WHATSAPP_MEDIA.md](docs/WHATSAPP_MEDIA.md)); everything else works without it. Step-by-step and a screenshot script: [docs/WHATSAPP_DEMO_QUESTIONS.md](docs/WHATSAPP_DEMO_QUESTIONS.md).

It was built and tested with a mocked Meta API and tried through an unofficial QR link; it is **not** an official WhatsApp Business deployment. The QR mode automates WhatsApp Web, which WhatsApp's terms do not allow, so use a spare number, keep approvals on, and never message people who did not write first.

![sample WhatsApp chart](docs/screenshots/whatsapp-chart-sample.png)

## Why
Cotton, soybean and tur farmers around Amravati sell into volatile mandi markets, usually with only today's price to go on. KrishiPulse shows recent trends, a 7- or 14-day forecast with an uncertainty band, and a plain-language suggestion (**wait / hold / sell soon**) in English or Marathi, and compares nearby mandis.

## How it works

```
Agmarknet CSV ─► 01_ingest_clean ─► Delta: bronze_prices (raw + source + timestamp)
                                    Delta: silver_prices (cleaned) ◄─ view: prices_clean
                                        │                    │
              02_forecast_mlflow ◄──────┘                    └─► 04_gold_analytics
                    │   for horizons 7 and 14: back-tests 6 models    Delta: gold_price_analytics,
                    │   per crop×mandi, picks the best, logs to MLflow gold_mandi_comparison
                    ▼
        Delta: forecasts, model_scores, forecast_facts, forecast_status
                    │
              03_advisory_llm  ── Databricks Foundation Model → EN + MR summaries
                    ▼
              Delta: advisories ─► Databricks App (Streamlit)
```

| Databricks feature | Where it is used |
|---|---|
| Unity Catalog volume + Delta tables | raw CSV storage, `prices_clean`, `forecasts`, `advisories` |
| Serverless notebooks + Git folder | `notebooks/` run straight from this repo |
| MLflow | one parent run + one nested run per crop/mandi: params, per-model MAE/RMSE/MAPE (see [Forecasting](#forecasting)) |
| Foundation Model API | farmer-friendly English and Marathi summaries (falls back to templates) |
| SQL warehouse + Databricks Apps | `app/` reads the Delta tables and serves the UI |

**App features:** crop and mandi selectors, English/Marathi toggle, a **7 / 14-day** forecast-period selector, 90-day history with the forecast and band, the chosen model with its MAE and RMSE, an expandable model-comparison table, a mandi comparison table, a **Download forecast (CSV)** button for the selected mandi (same six columns as before; the 14-day file name ends in `_14d`), a collapsible **How to read this** help box in both languages, and an explicit warning instead of a forecast when history is insufficient. The suggestion thresholds (±2% expected change over the horizon) are unchanged.

## Forecasting

All logic is in `src/kp_core.py` (pure pandas/numpy). MLflow handling is in `src/kp_tracking.py` so that `kp_core` never imports mlflow.

**Models (6).** `naive` (last price), `seasonal_naive` (last week repeated), `moving_avg_7`, `damped_trend`, `seasonal_damped` (damped trend plus a weekly pattern from the last 28 days) and `ridge_lag`, the ML model: a ridge regression on the last 14 prices (as ratios to the latest price), fitted separately for each day of the horizon. `ridge_lag` uses numpy only, so it adds no dependency.

**Evaluation.** Time-aware only: rolling-origin folds that always train on the past and test on the days that follow, so nothing from the future leaks into training. When at least 3 folds fit, the newest window is held out as a test set that is *not* used to choose the model; the older folds are the validation folds. Reported error metrics are MAE and RMSE (₹ per quintal) plus MAPE.

**Selection.** The model with the lowest validation MAE is used; ties go to the simpler (earlier) model. A complex model is therefore used only when it validates better. The app and CSV show the metrics measured on the held-out window when there is one, and say which basis applies.

**Minimum history.** At least `max(60, 30 + 2 × horizon)` daily points (60 for both 7 and 14 days), at least 60% of days actually observed (not forward-filled), a latest price no more than 14 days older than the reference date, and history is cut at any gap longer than 7 days. Otherwise no forecast is produced: the pair gets a `forecast_status` row with a reason, and the app shows *"Not enough historical data to generate a reliable forecast."* (also in Marathi) with the reason, and no download button.

**Horizon.** 7 or 14 days (any 1 to 14 is accepted by the code; the notebook widget `horizons` defaults to `7,14`). The uncertainty band is a random-walk heuristic (about 80%, from recent daily price swings); it is not calibrated on backtest errors.

**Results.** [`docs/MODEL_EVALUATION.md`](docs/MODEL_EVALUATION.md) has the full tables from `python scripts/evaluate_models.py`. They come from **synthetic data** and say nothing about real mandi prices. In that run, at 7 days `ridge_lag` had the lowest mean validation MAE (36.8 vs 39.4 for naive) and was selected most often; at 14 days naive had the lowest (69.0 vs 70.3 for `ridge_lag`) and was selected most often. On the held-out window the selected model beat naive in 11 of 24 pairs at 7 days but only 1 of 24 at 14 days, so longer forecasts should be treated with caution.

**MLflow.** `python scripts/run_forecast_local.py` runs the forecast with tracking; the backend is chosen automatically and printed:

| Backend | When | Where runs go |
|---|---|---|
| `databricks` | running on Databricks (notebook 02) | workspace MLflow experiment |
| `local-mlflow` | `pip install mlflow` installed locally | SQLite store in `mlruns_local/` (view with `mlflow ui --backend-store-uri sqlite:///mlruns_local/mlflow.db`) |
| `local-json` | mlflow missing | `mlruns_local/*.json` files |

Local runs are not Databricks runs; the tracked backend name is recorded in the run tags. Models are tracked by `MODEL_VERSION`; there is no Model Registry registration yet.

**New tables:** `model_scores` (per model, per pair, per horizon: validation and held-out MAE/RMSE/MAPE), `forecast_status` (per pair and horizon: whether a forecast was possible, and why not). `forecasts`, `forecast_facts` and `advisories` gained a `horizon` column. The app works with older tables that lack these.

## Quick start (local, no Databricks needed)

```bash
pip install -r requirements-dev.txt
python scripts/generate_sample_data.py      # synthetic Amravati-region prices
python scripts/build_demo_assets.py         # creates app/demo_*.csv
python -m pytest -q tests                   # core, tracking and headless-app tests
cd app && streamlit run main.py           # full 11-page app
```

Optional: `python scripts/evaluate_models.py` regenerates `docs/MODEL_EVALUATION.md`; `python scripts/run_forecast_local.py` runs forecasts with MLflow tracking (`pip install mlflow` for the local MLflow backend).

## Run on Databricks (Free Edition)
1. In your workspace: **Workspace → Create → Git folder**, paste this repo URL.
2. **Catalog → workspace → create schema `krishipulse`**, open Volumes → create volume `raw`, and upload your CSV (`data/sample_prices.csv` or a real Agmarknet export).
3. Run `notebooks/01_ingest_clean`, then `04_gold_analytics`, `02_forecast_mlflow` and `03_advisory_llm` (serverless compute). In notebook 01 set `csv_name` to your file name, `source` to a description of where it came from, and `synthetic` to `false` only for real data. Set the `endpoint` widget in notebook 03 to a chat model listed under **Serving**.

   **Or run it as a Workflow:** edit the notebook paths in [`workflows/krishipulse_pipeline.json`](workflows/krishipulse_pipeline.json) and create the job from it (**Workflows → Create job**, or `databricks jobs create --json @workflows/krishipulse_pipeline.json`). Task order: `ingest_clean` → (`gold_analytics`, `forecast`) → `advisory`. *This job definition has not yet been run on a workspace.*
4. **Compute → Apps → Create app** (custom), add a **SQL warehouse** resource with key `sql-warehouse`, point the app to the `app/` folder of the Git folder, and deploy.

> Free Edition limits: serverless only, up to 3 apps, and apps auto-stop after 24 hours, so restart the app before a demo.

## Data
- **Real data:** download daily commodity price reports from Agmarknet (agmarknet.gov.in) for Maharashtra markets and the crops you want. Any CSV with columns like `Arrival_Date, Market, Commodity, Modal_Price` works; headers are auto-mapped by `normalize_columns`. Aim for at least 1 year of daily history per market.
- **Synthetic data:** `scripts/generate_sample_data.py` makes realistic but **fake** prices for development. Do not present synthetic numbers as real market prices.

## Limitations
- Short-horizon forecasts only (7 or 14 days); they cannot foresee policy changes, weather shocks or MSP announcements. Accuracy figures so far are from synthetic data.
- The held-out window is a single 7- or 14-day period per pair, so per-pair metrics are noisy.
- The "confidence" label and the ±2% suggestion thresholds have not been recalibrated for 14 days.
- Output is an indicative estimate, **not financial advice**.

## Built with IBM Bob
See [`docs/BOB_USAGE.md`](docs/BOB_USAGE.md) for how Bob was used at each stage, with screenshots in `docs/screenshots/`.

## License
MIT, see [LICENSE](LICENSE).

<!-- KP-FEATURES:START -->
## New in this version: decision tools for farmers

KrishiPulse is now an 11-page Streamlit app (English and Marathi, works on a phone screen).
Start it with `cd app && streamlit run main.py`.

> **Honest note on data:** the bundled demo data is **synthetic**. Every page shows a yellow banner saying so.
> Nothing here uses real mandi prices until you load a real Agmarknet export.

### Pages

| Page | What it does | What it will not do |
|---|---|---|
| Dashboard | Latest prices, 7-day forecast, wait/hold/sell hint | Invent numbers |
| Mandi Prices | Compare mandis for one crop | |
| Price Forecast | The original forecast page | |
| **Mandi Profit Navigator** | Gross = quantity × modal price. Net = gross − transport − other charges, per mandi | Guess transport or charges. Blank means *unknown* and is shown as unknown, not zero |
| **Sell Decision Simulator** | Compares: sell today, after 7 days, after 14 days, or split by % | Tell you to buy or sell. Ranges appear only when there are at least 20 back-test errors |
| **Weather Intelligence** | Open-Meteo forecast with cache and failure handling; weather/price association | Claim causation. If the API fails it says "unavailable" |
| **Arrival Analytics** | Arrival trends and unusual-arrival flags, if arrival data exists | Make up arrivals. The sample data has none, so it says so |
| **Farmer Profile** | Saved crops, mandis, quantity, language. No login. Download/upload as JSON | Store more than it needs |
| **AI Assistant** | Answers price/forecast questions from the data (text only) | Write numbers itself. If data is missing it says so |
| **Alerts** | Price and arrival rules, daily summary, webhook delivery with de-duplication | |

### Architecture

```
Agmarknet CSV --> 01_ingest_clean --> Delta: prices_clean   (silver)
                                            |
                  02_forecast_mlflow <------+  (back-tests, MLflow runs)
                          |
                          v
        Delta: forecasts, advisories, model_scores, forecast_facts   (gold)
                          |
       03_advisory_llm (Foundation Model API, EN + MR)
                          |
                          v
        app/main.py  (Streamlit, 10 pages)  <--  app/kplib/*  (finance, scenarios,
                                                weather, arrivals, profile, alerts,
                                                assistant, quality)
```

### Databricks integration

Unity Catalog schema `workspace.krishipulse`, Delta tables, MLflow experiment, Foundation Model API, SQL warehouse and a Databricks App.
Medallion mapping, stated plainly: bronze = raw CSV in a Unity Catalog volume (not a Delta table), silver = `prices_clean`, gold = `forecasts`, `advisories`, `model_scores`, `forecast_facts`.
The notebooks use pandas plus Spark for Delta writes; this is a small data set, not a big-data pipeline.
Notebooks `04_arrivals_gold` and `05_quality_report` are written but have **not** been run on Databricks yet.

### Forecasting and evaluation

Models: naive, 7-day moving average, damped trend (and a seasonal model). Chosen per crop/mandi by rolling-origin back-test.
Uncertainty ranges come only from real back-test errors (empirical 80% range, at least 20 samples).
On the synthetic data the models are **almost the same as the naive baseline** (mean RMSE gain 0.38%, best case 3.28%), because the data behaves like a random walk.
Skill can only be judged on real data. See `docs/MODEL_EVALUATION.md` and `python scripts/evaluate_models.py`.

### Setup and environment variables

| Variable | Purpose |
|---|---|
| `DATABRICKS_WAREHOUSE_ID` | Read Delta tables on Databricks. If unset, demo CSVs are used |
| `KP_DATA_IS_SYNTHETIC` | `1` (default) shows the synthetic-data banner. Set `0` only with real data |
| `KP_PROFILE_DIR` | Optional folder to save farmer profiles locally |
| `KP_ALERT_WEBHOOK_URL` | Optional webhook for alerts |

```bash
pip install -r requirements-dev.txt
python -m pytest -q                       # 125 tests
python scripts/check_secrets.py           # secrets scan
python scripts/data_quality_report.py     # writes docs/DATA_QUALITY.md
python scripts/evaluate_models.py         # writes model metrics
python scripts/run_alerts.py --dry-run --rules docs/alert_rules.example.json
cd app && streamlit run main.py
```

Health check: Streamlit's built-in `/_stcore/health`. There is no separate REST API in this repo.

### Screenshots

![Dashboard](docs/screenshots/kp-dashboard.png)
![Profit Navigator](docs/screenshots/kp-profit-navigator.png)
![Sell Simulator](docs/screenshots/kp-sell-simulator.png)
![Assistant](docs/screenshots/kp-assistant.png)

### Known limitations

- Demo data is synthetic. No real Agmarknet data is loaded.
- Live weather was **not** tested (the build sandbox blocked the API). Databricks Free Edition may also block outbound internet.
- No arrivals data in the sample, so Arrival Analytics shows "unavailable".
- Distances are not included; transport costs are entered by the user.
- Assistant is text only (no voice). Marathi text is machine-drafted and needs a native-speaker check.
- Alert delivery is webhook only and was not tested against a real endpoint.
- Profiles persist only if `KP_PROFILE_DIR` is set; otherwise use JSON download/upload.
- Output is an indicative estimate, **not financial advice**.
<!-- KP-FEATURES:END -->

### WhatsApp Assistant (built and tested with a mocked API)
Farmers can ask price, forecast and sell-or-wait questions in English or Marathi. A free-allowance guardian stops all sending at the limit, queues messages, and answers them after recovery. It can link a spare number by QR scan (no Meta API key; unofficial WhatsApp Web, so the number can be banned) or use Meta's official API. It is **not connected to a live WhatsApp number** in the demo; sending is off by default. Try the simulation on the "WhatsApp Assistant" page. Details and limits: [docs/WHATSAPP_SETUP.md](docs/WHATSAPP_SETUP.md).

#### Run the real WhatsApp assistant on your own computer (2 commands)
The online Databricks demo only shows the **simulation** (a hosted app cannot hold a WhatsApp link). To try it for real, download this repository (green **Code** button, **Download ZIP**, unzip it) or `git clone` it, then open a terminal in that folder. You need Python 3.10+ and [Node.js 18+](https://nodejs.org).

```bash
python -m pip install -r requirements-whatsapp.txt     # command 1: Python packages
python scripts/run_whatsapp.py --app                   # command 2: API + WhatsApp bridge + the app
```

The second command starts everything, makes random secrets for that run (nothing is stored in the repo), installs the bridge on the first run (`npm install`, about 150 MB) and opens **http://127.0.0.1:3001**. Scan the QR there with a **spare** WhatsApp number (WhatsApp > Linked devices), approve your own number on the page, and send it `cotton price akola`, `cotton price chart akola` (a picture), `cotton pdf` (a PDF) or `full report cotton akola`. The Streamlit app is at http://localhost:8501. Press Ctrl+C to stop.

- Everything listens on `127.0.0.1` only. No WhatsApp Business account or Meta key is needed.
- **Unofficial:** the QR link automates WhatsApp Web, which WhatsApp's terms do not allow, so the number can be banned. Use a spare number and keep the approvals on.
- The prices are synthetic demo data and every reply says so. Photo/PDF reading and open farming questions need an optional `GEMINI_API_KEY` (see [docs/WHATSAPP_MEDIA.md](docs/WHATSAPP_MEDIA.md)); prices, charts and PDFs do not.
- More: [docs/WHATSAPP_REPORTS.md](docs/WHATSAPP_REPORTS.md).

