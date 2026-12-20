# 🌾 KrishiPulse

**Mandi price forecasts and sell/wait suggestions for farmers in the Amravati region, in English and Marathi.**
Built on Databricks for the Databricks User Group Amravati *Open Source Challenge*, developed with **IBM Bob**.

![license](https://img.shields.io/badge/license-MIT-green)

## Why
Cotton, soybean and tur farmers around Amravati sell into volatile mandi markets, usually with only today's price to go on. KrishiPulse shows recent trends, a 7-day forecast with an uncertainty band, and a plain-language suggestion (**wait / hold / sell soon**) in English or Marathi, and compares nearby mandis.

## How it works

```
Agmarknet CSV ─► 01_ingest_clean ─► Delta: prices_clean
                                        │
              02_forecast_mlflow ◄──────┘   back-tests 3 models per crop×mandi,
                    │                        picks the best, logs runs to MLflow
                    ▼
        Delta: forecasts, model_scores, forecast_facts
                    │
              03_advisory_llm  ── Databricks Foundation Model → EN + MR summaries
                    ▼
              Delta: advisories ─► Databricks App (Streamlit)
```

| Databricks feature | Where it is used |
|---|---|
| Unity Catalog volume + Delta tables | raw CSV storage, `prices_clean`, `forecasts`, `advisories` |
| Serverless notebooks + Git folder | `notebooks/` run straight from this repo |
| MLflow | one parent run + one nested run per crop/mandi: params, per-model back-test MAPE |
| Foundation Model API | farmer-friendly English and Marathi summaries (falls back to templates) |
| SQL warehouse + Databricks Apps | `app/` reads the Delta tables and serves the UI |

**Models** (in `src/kp_core.py`, pure pandas/numpy): naive, 7-day moving average, damped linear trend. Each crop/mandi pair is back-tested with rolling-origin validation and the lowest-MAPE model is used. The suggestion thresholds are ±2% expected change over 7 days.

## Quick start (local, no Databricks needed)

```bash
pip install -r requirements-dev.txt
python scripts/generate_sample_data.py      # synthetic Amravati-region prices
python scripts/build_demo_assets.py         # creates app/demo_*.csv
python -m pytest -q tests                   # 14 tests
cd app && streamlit run app.py
```

## Run on Databricks (Free Edition)
1. In your workspace: **Workspace → Create → Git folder**, paste this repo URL.
2. **Catalog → workspace → create schema `krishipulse`**, open Volumes → create volume `raw`, and upload your CSV (`data/sample_prices.csv` or a real Agmarknet export).
3. Run `notebooks/01_ingest_clean`, then `02_forecast_mlflow`, then `03_advisory_llm` (serverless compute). Set the `csv_name` widget in notebook 01 to your file name; set the `endpoint` widget in notebook 03 to a chat model listed under **Serving**.
4. **Compute → Apps → Create app** (custom), add a **SQL warehouse** resource with key `sql-warehouse`, point the app to the `app/` folder of the Git folder, and deploy.

> Free Edition limits: serverless only, up to 3 apps, and apps auto-stop after 24 hours, so restart the app before a demo.

## Data
- **Real data:** download daily commodity price reports from Agmarknet (agmarknet.gov.in) for Maharashtra markets and the crops you want. Any CSV with columns like `Arrival_Date, Market, Commodity, Modal_Price` works; headers are auto-mapped by `normalize_columns`. Aim for at least 1 year of daily history per market.
- **Synthetic data:** `scripts/generate_sample_data.py` makes realistic but **fake** prices for development. Do not present synthetic numbers as real market prices.

## Limitations
- Short-horizon statistical forecasts only; they cannot foresee policy changes, weather shocks or MSP announcements.
- Output is an indicative estimate, **not financial advice**.

## Built with IBM Bob
See [`docs/BOB_USAGE.md`](docs/BOB_USAGE.md) for how Bob was used at each stage, with screenshots in `docs/screenshots/`.

## License
MIT, see [LICENSE](LICENSE).
