# Final audit

## Completed (built and tested locally)
P4 to P10 modules, 10-page Streamlit app (English and Marathi), alerts runner, secrets scan, data-quality report, model evaluation script.

## Test results
- `python -m pytest -q`: **125 passed** (original 14 plus new).
- AppTest: all pages render with no exception in English and Marathi.
- Real Streamlit server plus headless Chrome: layout checked at 1280px and 390px; language switch checked both ways.
- `scripts/check_secrets.py`: no secrets found.
- Data quality: all checks pass except one warning (missing days; typical of the synthetic data).
- Health check `/_stcore/health`: ok.

## Databricks evidence (earlier phases)
Notebooks 01 to 03 run; 5 Delta tables; MLflow 25 runs; LLM advisories; Databricks App running.

## Model evaluation (synthetic data, horizon 7, 24 series, 95 origins each)
Mean MAE 38.5, mean RMSE 50.0, mean MAPE 0.59%. **RMSE gain over naive: mean 0.38%, max 3.28%.** The data is close to a random walk, so no real forecasting skill is shown. Real data is needed for that claim. Selected-model metrics reuse overlapping back-test windows, so they may be slightly optimistic. Ranges are empirical, not formal confidence intervals.

## Not done or not verified
- Live Open-Meteo weather and weather history.
- New pages reading Delta tables on Databricks; notebooks 04 and 05 on Databricks.
- Deployed app behaviour after the `main.py` change.
- Real webhook delivery; real Agmarknet data; native-speaker Marathi review.
- Voice assistant, distances, a REST API and P1 to P3 do not exist in this repo.
- Mobile checked only at 390px in headless Chrome, light theme.

## Manual steps left for you
1. Redeploy the Databricks App (the new `app.yaml` runs `main.py`).
2. Optionally re-run notebooks 02 and 03 on Databricks.
3. Check live weather on your machine.
4. Have a Marathi speaker read the Marathi text.
5. Fill `docs/BOB_USAGE.md` with your Bob screenshots.
6. Record the demo video.
7. In the form, describe Bob and Claude use exactly as in `docs/CLAUDE_BUILD_LOG.md`. Tick the MIT and individual-work boxes only if true.

## WhatsApp assistant
- Verified: signature check, duplicate webhooks ignored, no Meta call once the allowance is used, queued messages answered once on recovery, no phone numbers or secrets in admin output, `app/api` matches `api`.
- Not verified: real Meta API, current Meta pricing, voice notes, Marathi wording by a native speaker.
- Status wording to use: "built and tested with a mocked Meta API, not connected to a live number".
