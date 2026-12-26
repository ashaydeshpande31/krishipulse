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
