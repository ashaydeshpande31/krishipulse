## New in this version: decision tools for farmers

KrishiPulse is now a 10-page Streamlit app (English and Marathi, works on a phone screen).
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
