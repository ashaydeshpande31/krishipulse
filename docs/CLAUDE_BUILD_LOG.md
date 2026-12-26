# AI assistance log (honest)

This project used two AI tools. This page says who did what.

## IBM Bob (in the Bob IDE, on the project folder)
- `/init`: created `AGENTS.md` and `.bob/` (0.38 Bobcoins).
- Code review of `src/kp_core.py` and safe fixes.
- Seasonal model check and tests (17 tests passed at that point); regenerated demo CSVs.
- Added a CSV download button and a "How to read this" help box (English and Marathi) to `app/app.py`; tested with Streamlit AppTest and in the browser.
- Evidence: screenshots in `docs/screenshots/` and `docs/BOB_USAGE.md`.

## Claude (chat assistant)
- Project idea, first version of the pipeline, notebooks, Streamlit app and tests.
- The P4 to P10 modules, the 10-page navigation, the extra tests, scripts and these docs.

## Rules followed
- No fake prices, distances, weather or arrivals. Missing data is shown as unavailable.
- Synthetic data is labelled everywhere.
- Anything not run is marked "prepared" or "not verified" in `docs/FINAL_AUDIT.md`.
