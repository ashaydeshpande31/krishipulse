# KrishiPulse Anywhere: implementation plan

Status: stages 0 to 7 below. Real WhatsApp sending is **off by default** (`WA_LIVE_SEND=false`) and must only be switched on after the mocked tests in `tests/test_wa_*.py` pass.

## 0. What the inspection found (differs from the brief)

| Brief assumed | Reality in this repo |
|---|---|
| Existing FastAPI backend with `/prices`, `/mandis`, `/analytics`, `/forecast` | **Does not exist.** `docs/PLAN.md` and `docs/FINAL_AUDIT.md` say so. The app is Streamlit-only. |
| P1 to P3 services | Replaced by the pipeline notebooks 01 to 05, `src/kp_core.py` (forecasting, 6 models, MAE/RMSE, insufficient-history state) and `app/kplib/` (data, finance, scenarios, arrivals, weather, alerts, profile, assistant). |
| Gold-layer datasets | `prices_clean`, `forecasts`, `advisories` (+ optional `arrivals_daily`), read by `kplib.data.load_bundle()` from a SQL warehouse, falling back to `app/demo_*.csv` (synthetic). |
| Arrivals data | None in the demo data. Arrival questions must answer "not available". |
| Farmer location / transport distances | Not in the data. Net revenue is shown only for costs the farmer supplies. |

Consequences:

1. A **new, small FastAPI service** (`api/`) is needed anyway for the webhook. It reuses `kplib` and `kp_core`; it does not copy forecasting or analytics logic.
2. I add three thin read-only endpoints (`/v1/prices`, `/v1/mandis`, `/v1/forecast`) over the same data bundle. They are not the full P4 REST layer.
3. Databricks Apps require authenticated users, so a public Meta webhook should run on a separate public HTTPS host (any free tier, or a local tunnel for testing). The Streamlit admin page talks to this service. This is documented, not verified here.
4. `AGENTS.md` says "logic in `kp_core.py`". WhatsApp code is I/O and persistence, not forecasting, so it lives in `api/whatsapp/`. Forecasting, advice, scenarios and alerts stay in `kp_core` / `kplib` and are only called.

## 1. Architecture

```
Farmer ─► Meta Cloud API ─► POST /webhook/whatsapp (FastAPI)
                               │ verify X-Hub-Signature-256, parse, 200 fast
                               ▼
                         Processor.handle_inbound
        idempotency (wamid) ─► farmer upsert/consent ─► rate limit ─► NLU (language, intent)
                               │
                  Guardian.decide(farmer, now) ── allowance / window / paid flag
                  │ allow                          │ deny
                  ▼                                ▼
   IntelligenceService (kplib + kp_core,    inbound.status = QUEUED_DUE_TO_LIMIT
   cached Bundle, no Spark per message)      or QUEUED_OUTSIDE_WINDOW (nothing sent)
                  ▼
        WhatsAppClient.send (timeout, backoff retry) ─► outbound row ─► status webhooks
                                                          (sent / delivered / read / failed)
SQLite store (WAL): farmers, inbound, outbound, alert_rules, alert_deliveries,
settings, usage_events, schema_version
Streamlit "WhatsApp Assistant" page ─► /admin/* (token) or the local store
```

## 2. Safety rules enforced in code

- Fail closed: invalid or missing signature = 403 (unless `WA_ALLOW_UNSIGNED=true`, local dev only).
- One reply per inbound message: `outbound.in_reply_to` is unique; duplicate webhooks return 200 without work.
- Opt-out (`STOP`, `थांबा`) is honoured before anything else; no proactive message goes to an opted-out farmer.
- Free-form replies only inside the 24-hour customer-service window (from the farmer's last inbound message). Outside it, the message stays queued unless paid messaging is enabled **and** an approved template is configured.
- Over the allowance with paid messaging disabled: no API call at all; the question is stored as `QUEUED_DUE_TO_LIMIT`. The limit notice is sent only if `limit_notice` is enabled by the admin, and at most once per farmer per period.
- Nothing is marked delivered unless a Meta status webhook said so. In dry-run mode rows are `DRY_RUN`, never `SENT`.
- Data answers come only from the data bundle. Demo data is labelled as demo/synthetic in every reply. No LLM writes numbers.
- Tokens and phone numbers never appear in logs (phones are masked or hashed).

## 3. Free-tier guardian (configurable, not hardcoded)

- `allowance` (default 1000 messages per period, self-imposed cap), thresholds 80/90/100 %, billing period reset day, `allow_paid` (default off), `auto_queue` (default on), `limit_notice` (default off).
- Usage is **recomputed from stored outbound rows** for the current period (verified usage), not from a counter.
- Estimated billable = messages sent beyond the allowance with paid enabled, plus template messages outside the window. Cost is shown only if the admin configured rates (`WA_RATES_JSON`); otherwise "rate not configured".
- I could not fetch Meta's pricing pages from this environment, so no price or free-tier rule is asserted in code. The allowance is deliberately conservative: every accepted outbound message counts.

## 4. Stages and tests

| Stage | Deliverable | Tests |
|---|---|---|
| 1 | `config.py`, `store.py` (SQLite + migrations) | schema, idempotent inserts, masking |
| 2 | `webhook.py`, `client.py`, `stt.py` | verify challenge, signature, parsing (text, interactive, audio, status), retry/backoff, dry run |
| 3 | `nlu.py`, `intelligence.py` | EN/MR intents, price, compare, forecast, sell simulator, arrivals unavailable, demo label, Databricks fallback |
| 4 | `guardian.py`, `processor.py` | thresholds 80/90/100, exhaustion queue, recovery, window rules, duplicates, opt-out, failures |
| 5 | `api/main.py`, `app/views/whatsapp_admin.py` | TestClient webhook end-to-end with mocked Meta; AppTest for the page |
| 6 | full suite | existing 192 tests must still pass |
| 7 | `.env.example`, README, usage export for Databricks | secrets scan test |

## 5. Not in scope / known gaps (to be repeated in the final report)

- Text-to-speech replies are not implemented. Speech-to-text is a provider hook; with no provider configured, voice notes get a "please type" reply.
- Nothing has been run against the real Meta API or a real Databricks workspace.
- Message templates must be created and approved in Meta Business Manager by the admin.
- Weather is not part of WhatsApp answers (the live weather API was never verified).
