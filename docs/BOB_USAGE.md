# How IBM Bob was used

> Fill this in as you work. For each row, save the screenshot in `docs/screenshots/` and replace the placeholders. Judges look for *active* use of Bob, so be specific about what Bob did and what you changed or rejected.

| # | Stage | Bob mode / feature | Prompt (short) | What Bob produced | What I changed | Screenshot |
|---|---|---|---|---|---|---|
| 1 | Project context | `/init`, AGENTS.md | | | | `screenshots/01-init.png` |
| 2 | Planning | Plan mode | | | | `screenshots/02-plan.png` |
| 3 | Core logic | Code mode | | | | `screenshots/03-core.png` |
| 4 | Notebooks | Code mode + approvals | | | | `screenshots/04-notebooks.png` |
| 5 | Streamlit app | Code mode | | | | `screenshots/05-app.png` |
| 6 | Tests | Code mode | | | | `screenshots/06-tests.png` |
| 7 | Bug fix / review | Debug / Ask | | | | `screenshots/07-review.png` |
| 8 | README + docs | Code mode | | | | `screenshots/08-docs.png` |
| 9 | Usage dashboard | Bobalytics | | | | `screenshots/09-usage.png` |

## Honest notes
- What worked well with Bob:
- What I had to correct by hand:

## Databricks evidence checklist
- [ ] Catalog Explorer: tables `prices_clean`, `forecasts`, `model_scores`, `forecast_facts`, `advisories`
- [ ] Notebook runs 01 to 03 with outputs visible
- [ ] MLflow experiment with nested runs and MAPE metrics
- [ ] Foundation Model endpoint used in notebook 03 (or note that the template fallback ran)
- [ ] Databricks App running, with the URL in the README

## WhatsApp assistant: who did what (honest split)
- **IBM Bob:** the foundation (webhook, store, free allowance guardian, sender, STT hook, `docs/WHATSAPP_PLAN.md`) and 95 mocked tests. Commit `de4257f`. Add your Bob screenshots for these two sessions to the table above.
- **Claude (not Bob):** question answering, recovery, alerts, admin page, FastAPI service, simulation, their tests and `docs/WHATSAPP_SETUP.md`.

## UI polish
IBM Bob (Agent mode) did this in three passes. Add your Bob screenshots for each pass under `docs/screenshots/`.
- **Plan:** read `app/main.py`, all 10 `app/views/*.py`, `app/app.py` and `tests/test_app_smoke.py`, then listed every page and what had to stay (nothing removed, renamed or moved; no logic changes outside the UI files).
- **Code:** one design system in `app/kplib/ui.py` (CSS injected once from `main.py`, `card()`, `kpi()`/`kpi_row()`, `chip()`, `section_header()`, `chart()`); Dashboard hero with CSS-only count-up KPIs, "Today's best action", "Start guided demo" tour (7 steps, `st.page_link`), "Under the hood" section; section headers, chips, spinners and one chart palette on the other pages; language switch moved to the top of the sidebar; mobile stacking, 44px+ tap targets, keyboard focus outlines, chart descriptions for screen readers; `app/.streamlit/config.toml` (green primary colour).
- **Review:** ran the AppTest smoke tests in English and Marathi after the page edits, drove the guided tour with AppTest, and looked at headless-Chrome screenshots (light, dark, 390px mobile, Marathi). Fixed what the screenshots showed (hero hidden under the top bar, vertical chart labels).
- **Limits (honest notes):** "Under the hood" lists only what is in the repo; the bundled demo summaries come from the rule-based template, not the Foundation Model, and the page says so. `app/app.py` (Price Forecast) was not edited; it gets the new CSS and sidebar only. No web font is loaded (works offline on Databricks); Streamlit's bundled font is used with a system fallback stack for Devanagari.

- **Claude (not Bob):** the QR bridge mode (whatsapp-bridge/, BridgeClient, daily cap) that replaces the Meta API key.
