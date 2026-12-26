# Data sources: verification status

Checked 2026-12-26 from the project machine. "Verified" means I read the vendor page or called the endpoint; "Unverified" means it must be confirmed before relying on it.

| Source | Use | Status | Notes |
|---|---|---|---|
| **data.gov.in** "Current Daily Price of Various Commodities from Various Markets (Mandi)" (Agmarknet data) | Prices (min / max / modal), arrivals if present in the resource | **Partly verified** | The dataset page states content is licensed under **GODL-India** (Government Open Data License). Calling `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070?format=json&limit=1` without a key returned **HTTP 400**, so an API key from data.gov.in is required (register on the portal). **Not verified:** update frequency, which fields (e.g. arrival quantity) the resource returns, per-key rate limits, history depth. |
| **Agmarknet** (agmarknet.gov.in) CSV export | Prices, historical download | **Unverified** | Manual export; column names vary, which `normalize_columns` already tolerates. Check the site's terms before redistributing the data. |
| **eNAM** (enam.gov.in) | Trade prices and arrivals | **Unverified** | I found no documented public API. Treat as a manual/CSV source until confirmed. |
| **Open-Meteo** Forecast API (`/v1/forecast`) | Temperature, humidity, rainfall, 16-day forecast | **Verified** | No API key needed. Free tier is **non-commercial only**, under 10,000 calls/day, 5,000/hour, 600/min, data under **CC BY 4.0** (attribution required). Supports `daily=precipitation_sum,temperature_2m_max,...` and `timezone`. Commercial use needs a paid plan. |
| **Open-Meteo** Historical Weather API | Weather history for model features | **Unverified** | Documented in the site navigation but its terms/limits were not read separately. |
| **CSV upload / synthetic sample** | Offline and demo use | Built in | `data/sample_prices.csv` is **synthetic**. It must always be labelled as such (`is_synthetic` column, UI badge). |

## Rules for the pipeline

1. Every bronze row records `source`, `ingested_at` and `is_synthetic`.
2. If a live source is unreachable or unconfigured, the pipeline uses the last good silver data or the labelled sample, and the UI shows the data source and its last-updated timestamp.
3. Arrival quantities and weather are shown only if a real or clearly labelled source supplies them. There is no synthetic arrivals/weather data presented as real.
4. Attribution: "Weather data by Open-Meteo.com (CC BY 4.0)" and "Price data: Agmarknet via data.gov.in, GODL-India" appear in the app footer and README once those sources are used.

## To do before enabling live ingestion

- Register a data.gov.in API key and store it as a Databricks secret (`KP_DATAGOV_API_KEY`), never in code.
- Call the resource once with the key and record the real field list, update cadence and available history here.
- Confirm Agmarknet/eNAM terms for storage and redistribution.
