"""KrishiPulse API (FastAPI).  Run from the repository root:  uvicorn api.main:create_app --factory --port 8000

Endpoints
  GET  /health                          liveness
  GET  /webhook/whatsapp                Meta webhook verification (hub.challenge)
  POST /webhook/whatsapp                incoming messages and delivery statuses (signature required)
  POST /bridge/inbound                  message from whatsapp-bridge/ (QR mode; X-Bridge-Token)
  GET  /admin/usage                     usage vs allowance, queue and failures (X-Admin-Token)
  POST /admin/recover                   answer queued questions if the guardian allows (X-Admin-Token)
  POST /admin/alerts/run                evaluate and send due alerts (X-Admin-Token)

Credentials come only from environment variables (.env is never committed). With WA_LIVE_SEND unset,
replies are recorded as DRY_RUN and nothing is sent to Meta.
"""
from __future__ import annotations

import hmac
from datetime import datetime, timezone

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request, Response

from . import whatsapp  # noqa: F401  (also puts app/ and src/ on sys.path via api/__init__)
from .whatsapp import admin as adm
from .whatsapp.client import make_client, opaque_id
from .whatsapp.config import Settings
from .whatsapp.guardian import Guardian
from .whatsapp.intelligence import IntelligenceService
from .whatsapp.media import MediaReader
from .whatsapp.processor import Processor
from .whatsapp.proactive import send_alerts, send_summaries
from .whatsapp.recovery import recover_queue
from .whatsapp.store import Store
from .whatsapp.webhook import parse_payload, verify_challenge, verify_signature

MAX_BODY = 1_000_000
MAX_BRIDGE_BODY = 12_000_000   # a photo or PDF arrives as base64 inside the bridge message


def _now():
    return datetime.now(timezone.utc)


def create_app(settings: Settings | None = None, client=None, bundle_loader=None, media_reader=None) -> FastAPI:
    settings = settings or Settings.from_env()
    store = Store(settings.db_path, settings.phone_salt)
    reader = media_reader or MediaReader(settings)          # reads photos / PDFs and answers general questions
    reader = reader if reader.available else None           # no GEMINI_API_KEY: those features stay off
    service = IntelligenceService(store, bundle_loader, llm=reader)
    proc = Processor(settings, store, client or make_client(settings), service.respond, Guardian(settings, store),
                     media=reader)
    app = FastAPI(title="KrishiPulse API", docs_url=None, redoc_url=None)
    app.state.settings, app.state.store, app.state.proc, app.state.service = settings, store, proc, service

    def need_admin(token: str | None):
        if not settings.admin_token or not token or not hmac.compare_digest(token, settings.admin_token):
            raise HTTPException(status_code=401, detail="admin token required")

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": adm.connection(settings)["mode"], "media_reading": reader is not None}

    @app.get("/webhook/whatsapp")
    def verify(request: Request):
        challenge = verify_challenge(dict(request.query_params), settings.verify_token)
        if challenge is None:
            raise HTTPException(status_code=403, detail="verification failed")
        return Response(content=challenge, media_type="text/plain")

    def _process(body: bytes, attachments: dict | None = None):
        import json
        try:
            batch = parse_payload(json.loads(body))
        except ValueError:
            return
        for m in batch.messages:       # a photo / PDF travels beside the Meta-shaped payload, never inside the database
            if attachments and m.wamid in attachments:
                m.attachment = attachments[m.wamid]
        proc.handle_batch(batch, _now())

    @app.post("/webhook/whatsapp")
    async def incoming(request: Request, background: BackgroundTasks,
                       x_hub_signature_256: str | None = Header(default=None)):
        body = await request.body()
        if len(body) > MAX_BODY:
            raise HTTPException(status_code=413, detail="payload too large")
        if not settings.allow_unsigned and not verify_signature(body, x_hub_signature_256, settings.app_secret):
            raise HTTPException(status_code=403, detail="bad signature")
        background.add_task(_process, body)  # answer Meta fast; duplicates are ignored by message id
        return {"status": "received"}

    @app.post("/bridge/inbound")
    async def bridge_inbound(request: Request, background: BackgroundTasks,
                             x_bridge_token: str | None = Header(default=None)):
        """A message the QR bridge received. Turned into the same structure a Meta webhook gives, so the
        duplicate check, consent, guardian and answers are exactly the ones already tested."""
        if not settings.is_bridge or not settings.bridge_token or not x_bridge_token \
                or not hmac.compare_digest(x_bridge_token, settings.bridge_token):
            raise HTTPException(status_code=401, detail="bridge token required")
        body = await request.body()
        if len(body) > MAX_BRIDGE_BODY:
            raise HTTPException(status_code=413, detail="payload too large")
        import json
        try:
            m = json.loads(body)
            mid, phone = opaque_id(str(m["id"])[:200]), "".join(ch for ch in str(m["from"]) if ch.isdigit())
            ts = int(m.get("timestamp") or _now().timestamp())
            kind = "text" if m.get("type", "text") == "text" else "other"
            media = m.get("media")
            att = None
            if isinstance(media, dict):   # a photo or PDF, or a note that the bridge skipped it (too big, wrong type)
                att = {"skipped": str(media["skipped"])[:20]} if media.get("skipped") else \
                      {"data": str(media.get("data", "")), "mime": str(media.get("mime", ""))[:100]}
            raw = {"id": mid, "from": phone, "timestamp": str(ts), "type": kind, "text": {"body": str(m.get("text", ""))}}
        except (ValueError, KeyError, TypeError):
            raise HTTPException(status_code=400, detail="bad message")
        payload = {"object": "whatsapp_business_account", "entry": [{"id": "bridge", "changes": [{
            "field": "messages", "value": {"messaging_product": "whatsapp", "metadata": {"phone_number_id": ""},
                                           "messages": [raw], "statuses": []}}]}]}
        background.add_task(_process, json.dumps(payload).encode(), {mid: att} if att else None)
        return {"status": "received"}

    @app.get("/admin/usage")
    def usage(x_admin_token: str | None = Header(default=None)):
        need_admin(x_admin_token)
        return adm.snapshot(settings, store, _now())

    @app.post("/admin/recover")
    def recover(x_admin_token: str | None = Header(default=None)):
        need_admin(x_admin_token)
        return recover_queue(proc, service.respond, _now())

    @app.post("/admin/alerts/run")
    def alerts(x_admin_token: str | None = Header(default=None)):
        need_admin(x_admin_token)
        b = service.bundle()
        return {"alerts": send_alerts(proc, b, _now()), "summaries": send_summaries(proc, b, _now())}

    return app

