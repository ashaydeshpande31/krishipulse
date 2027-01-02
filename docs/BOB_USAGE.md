# How IBM Bob was used

This page says plainly what IBM Bob did and what was built with another AI assistant (Claude), so reviewers can check the claim against the git history.

## Summary

| Area | Built by | Evidence |
|---|---|---|
| WhatsApp foundation: webhook, message store, free-allowance guardian, sender, speech-to-text hook, `docs/WHATSAPP_PLAN.md`, 95 mocked tests | **IBM Bob** | commit `de4257f` |
| App UI polish, first pass: design system in `app/kplib/ui.py`, dashboard hero, guided tour, mobile stacking, accessibility | **IBM Bob** (Agent mode) | commit `86a1fab` |
| Project setup, `AGENTS.md`, notebooks, forecasting core and Databricks pieces | see the table below | add Bob screenshots |
| Finance, scenario, weather, arrivals, profile, assistant and alerts modules (P4 to P10) and their tests | **Claude** | `docs/CLAUDE_BUILD_LOG.md` |
| WhatsApp question answering, recovery, admin page, QR bridge, photo/PDF reading, chart and PDF replies, local launcher | **Claude** | `docs/WHATSAPP_*.md`, git history |
| Premium UI layer (`app/kplib/premium.py`), top bar, logo, UI consistency audit | **Claude** | git history |

Nothing built by Claude is described as Bob's work anywhere in this repository or in the submission form.

## Bob sessions (fill one row per session, with a screenshot in `docs/screenshots/`)

| # | Stage | Bob mode / feature | Prompt (short) | What Bob produced | What I changed or rejected | Screenshot |
|---|---|---|---|---|---|---|
| 1 | WhatsApp foundation | Agent / Code mode | | Webhook, store, guardian, sender, plan doc, 95 tests (`de4257f`) | | `screenshots/bob-01-whatsapp.png` |
| 2 | UI polish: plan | Plan mode | | Page-by-page list of what must stay | | `screenshots/bob-02-ui-plan.png` |
| 3 | UI polish: code | Agent mode | | Design system, hero, guided tour, mobile and accessibility fixes (`86a1fab`) | | `screenshots/bob-03-ui-code.png` |
| 4 | UI polish: review | Agent mode | | Ran smoke tests in English and Marathi, checked headless screenshots | | `screenshots/bob-04-ui-review.png` |
| 5 | Other Bob sessions (init, notebooks, tests, docs, Bobalytics) | add rows | | | | |

## Honest notes
- What worked well with Bob:
- What I had to correct by hand:

## Databricks evidence checklist
- [ ] Catalog Explorer: tables `prices_clean`, `forecasts`, `model_scores`, `forecast_facts`, `advisories`
- [ ] Notebook runs 01 to 03 with outputs visible
- [ ] MLflow experiment with nested runs and MAPE metrics
- [ ] Foundation Model endpoint used in notebook 03 (or a note that the template fallback ran; the bundled demo summaries come from the rule-based template)
- [ ] Databricks App running, with the URL in the submission

## Limits
- The hosted Databricks App shows the WhatsApp **simulation** only; real WhatsApp runs locally (see README).
- The demo data is synthetic. No real mandi price is claimed.
- The WhatsApp QR mode is unofficial and can get a number banned; use a spare number.
