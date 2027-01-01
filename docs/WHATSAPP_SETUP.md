# WhatsApp Assistant: setup and honest status

## Status in one line
Built and tested with a **mocked Meta API**. It is **not connected to a live WhatsApp number**. Real sending is **off** by default (`WA_LIVE_SEND=false`, dry run).

## What exists
| Part | Where | Built by |
|---|---|---|
| Webhook parsing, signature check, store, free-allowance guardian, sender with retries, STT hook | `api/whatsapp/` | IBM Bob (see `docs/WHATSAPP_PLAN.md`) |
| Question answering (English and Marathi) from the app's own data | `api/whatsapp/intelligence.py` | Claude |
| Queue recovery, proactive alerts and daily summaries, admin helpers, simulation | `recovery.py`, `proactive.py`, `admin.py`, `simulate.py` | Claude |
| FastAPI service | `api/main.py` | Claude |
| Admin page ("WhatsApp Assistant") | `app/views/whatsapp.py` | Claude |

## What it answers
Price today, compare nearby mandis, 7 and 14 day forecast (labelled as an estimate, never an actual price), a sell-now / wait / split scenario (needs a quantity; unknown costs are NOT deducted), "what changed this week", best mandi, arrivals, and an explanation of the numbers. Send `MENU` for the list. `LANGUAGE MARATHI` switches language. `STOP` opts out.

Every reply says when the data is demo data. Nothing is invented: if data is missing, it says so.

## Free allowance guardian
The allowance is a number you set (`WA_ALLOWANCE`, default 1000 conversations a month). I could not verify Meta's current pricing, so check it yourself before relying on it.
- At 80%, 90% and 100% a warning is logged once.
- At 100% the app makes **no** Meta call. New questions are saved as `QUEUED_DUE_TO_LIMIT`.
- When the allowance is raised or a new period starts, "Recover queue" answers them oldest first, once each.
- Outside WhatsApp's 24 hour window a free-form reply is not allowed, so those stay queued.
- Alerts and summaries only send when they are free and inside the window.

## Try it without WhatsApp
1. Open the **WhatsApp Assistant** page. It runs a simulation with fake phone numbers.
2. Click "Run a simulated day": 6 answered, 3 queued at the limit.
3. Click "Raise allowance to 20 and recover the queue": the 3 queued messages are answered.

## Run the service locally
```
pip install -r requirements-api.txt
copy .env.example .env      # then fill in your own values, never commit .env
uvicorn api.main:create_app --factory --port 8000
```
Env vars: `WA_VERIFY_TOKEN`, `WA_APP_SECRET`, `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, `WA_LIVE_SEND`, `WA_DB_PATH`, `WA_ALLOWANCE`, `WA_ADMIN_TOKEN`. Phone numbers are stored hashed and shown only as a short id.

## QR mode (no Meta account, no API key)
Same idea as the Bulk WhatsApp Messenger: link a **spare** phone number by scanning a QR (WhatsApp Web, `whatsapp-web.js`). The small Node program in `whatsapp-bridge/` receives messages and sends replies slowly, one at a time. Every decision (answers, consent, caps, queue) stays in the Python API.

```
farmer -> WhatsApp -> whatsapp-bridge (Node) -> POST /bridge/inbound -> KrishiPulse API
farmer <- WhatsApp <- whatsapp-bridge (Node) <- POST /send           <- KrishiPulse API
```
Setting `WA_TRANSPORT=bridge` changes the rules: there is no 24 hour window and no Meta billing, so the guardian uses a **daily cap** (`WA_DAILY_CAP`, default 100 replies per rolling 24 hours) plus the monthly allowance. At either cap it makes no call, saves the question in the queue, and answers it once on recovery.

Safety: this is **unofficial**. WhatsApp's terms do not allow automating WhatsApp Web, and the number can be banned. Use a spare number, keep `BRIDGE_ALLOWLIST` set for demos (only those numbers get answers), and never message people who did not write first. The linked session lives in `whatsapp-bridge/.wwebjs_auth/` on your laptop and is git-ignored. Never commit it. The bridge listens on 127.0.0.1 only and every call needs the shared token.

Run it (two windows, from the repo root):
```
# window 1: API
$env:PYTHONPATH="app"; $env:WA_TRANSPORT="bridge"; $env:WA_BRIDGE_TOKEN="a-long-random-word-123"; $env:WA_LIVE_SEND="true"; $env:WA_DAILY_CAP="20"; $env:WA_ADMIN_TOKEN="another-word"; $env:WA_DB_PATH="$PWD\wa_real.db"
python -m uvicorn api.main:create_app --factory --port 8000

# window 2: bridge (first time: npm install). It prints the page address; the QR is in the browser, not in PowerShell
cd whatsapp-bridge; npm install
$env:WA_BRIDGE_TOKEN="a-long-random-word-123"; $env:BRIDGE_ALLOWLIST="91YOURNUMBER"; $env:KP_API_URL="http://127.0.0.1:8000"
node index.js
```
Open **http://127.0.0.1:3001** in your browser, paste the bridge token, and scan the QR shown there with the spare phone (WhatsApp > Linked devices). The page then shows the link status, counters, a live chat view (numbers masked, kept in memory only) and a Disconnect button. Then message that number from a phone in the allowlist.

## Official route: Meta Cloud API (not done)
1. Create a Meta developer app and a WhatsApp test number.
2. Host `api.main` on a public HTTPS server. The Databricks App cannot receive the webhook, so this is a separate service.
3. Set the webhook URL to `/webhook/whatsapp` with your verify token.
4. Set the env vars, then `WA_LIVE_SEND=true`. Test with your own number first.

## Limits
- Not tested against real Meta.
- Voice notes: only a hook (`stt.py`), no speech provider is wired.
- Text only.
- Marathi text is machine drafted, not reviewed by a native speaker.
- `app/api/` is a generated copy of `api/` for the Databricks deploy. Run `python scripts/sync_api_to_app.py` after changing `api/`; a test checks they match.
