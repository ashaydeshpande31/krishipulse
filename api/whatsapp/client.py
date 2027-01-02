"""Outgoing WhatsApp Cloud API client: timeouts, bounded retries with exponential backoff, dry-run."""
from __future__ import annotations

import time
from dataclasses import dataclass

from kplib.log import log_event

from .config import Settings

RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER_S = 30.0


@dataclass
class SendResult:
    ok: bool
    wamid: str | None = None
    status_code: int | None = None
    error: str = ""
    retryable: bool = False
    attempts: int = 0
    dry_run: bool = False


# ---- payload builders (WhatsApp limits: body 1024 for interactive, 4096 for text) ----
def text_payload(to: str, body: str) -> dict:
    return {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "text",
            "text": {"preview_url": False, "body": body[:4096]}}


def buttons_payload(to: str, body: str, buttons: list) -> dict:
    """Up to 3 reply buttons: [(id, title)], title max 20 characters."""
    rows = [{"type": "reply", "reply": {"id": i[:256], "title": t[:20]}} for i, t in buttons[:3]]
    return {"messaging_product": "whatsapp", "to": to, "type": "interactive",
            "interactive": {"type": "button", "body": {"text": body[:1024]}, "action": {"buttons": rows}}}


def list_payload(to: str, body: str, button_label: str, rows: list) -> dict:
    """Up to 10 rows: [(id, title, description)], title max 24 characters."""
    items = [{"id": i[:200], "title": t[:24], **({"description": d[:72]} if d else {})} for i, t, d in rows[:10]]
    return {"messaging_product": "whatsapp", "to": to, "type": "interactive",
            "interactive": {"type": "list", "body": {"text": body[:1024]},
                            "action": {"button": button_label[:20], "sections": [{"title": "KrishiPulse", "rows": items}]}}}


def template_payload(to: str, name: str, lang: str, params: list) -> dict:
    comp = [{"type": "body", "parameters": [{"type": "text", "text": str(p)[:1024]} for p in params]}] if params else []
    return {"messaging_product": "whatsapp", "to": to, "type": "template",
            "template": {"name": name, "language": {"code": lang}, "components": comp}}


def _error_text(resp) -> str:
    try:
        err = resp.json().get("error", {})
        return f"{err.get('code', '')} {err.get('message', '')}".strip()[:300]
    except Exception:
        return f"HTTP {getattr(resp, 'status_code', '?')}"


class WhatsAppClient:
    """Real client. Never logs the access token or message bodies."""

    def __init__(self, settings: Settings, session=None, sleeper=time.sleep):
        if session is None:
            import requests
            session = requests.Session()
        self.s, self.session, self.sleep = settings, session, sleeper

    @property
    def url(self) -> str:
        return f"{self.s.graph_base}/{self.s.api_version}/{self.s.phone_number_id}/messages"

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.s.access_token}", "Content-Type": "application/json"}

    def send(self, payload: dict) -> SendResult:
        last = SendResult(False, error="not attempted")
        for attempt in range(1, self.s.max_retries + 1):
            try:
                r = self.session.post(self.url, json=payload, headers=self._headers(), timeout=self.s.timeout_s)
            except Exception as e:  # timeouts and connection errors: safe to retry
                last = SendResult(False, error=type(e).__name__, retryable=True, attempts=attempt)
                log_event("whatsapp send transport error", level=40, attempt=attempt, error=type(e).__name__)
                delay = self.s.backoff_base_s * 2 ** (attempt - 1)
            else:
                if 200 <= r.status_code < 300:
                    try:
                        wamid = r.json()["messages"][0]["id"]
                    except Exception:
                        return SendResult(False, status_code=r.status_code, error="response had no message id",
                                          attempts=attempt)
                    return SendResult(True, wamid=wamid, status_code=r.status_code, attempts=attempt)
                retryable = r.status_code in RETRY_STATUS
                last = SendResult(False, status_code=r.status_code, error=_error_text(r), retryable=retryable,
                                  attempts=attempt)
                log_event("whatsapp send rejected", level=40, status=r.status_code, attempt=attempt, retryable=retryable)
                if not retryable:
                    return last
                try:
                    delay = min(float(r.headers.get("Retry-After", "")), MAX_RETRY_AFTER_S)
                except (TypeError, ValueError):
                    delay = self.s.backoff_base_s * 2 ** (attempt - 1)
            if attempt < self.s.max_retries:
                self.sleep(delay)
        return last

    def download_media(self, media_id: str) -> tuple[bytes, str] | None:
        """Fetch a voice note. Returns (bytes, mime) or None on any failure."""
        base = f"{self.s.graph_base}/{self.s.api_version}/{media_id}"
        try:
            meta = self.session.get(base, headers=self._headers(), timeout=self.s.timeout_s)
            if meta.status_code != 200:
                return None
            info = meta.json()
            data = self.session.get(info["url"], headers=self._headers(), timeout=self.s.timeout_s)
            return (data.content, info.get("mime_type", "audio/ogg")) if data.status_code == 200 else None
        except Exception as e:
            log_event("whatsapp media download failed", level=40, error=type(e).__name__)
            return None


def opaque_id(raw: str) -> str:
    """WhatsApp Web message ids contain the phone number ("true_9198...@c.us_ABC"). Store only a stable hash."""
    import hashlib
    return "wb-" + hashlib.sha256(str(raw).encode()).hexdigest()[:32]


class BridgeClient:
    """Sends through whatsapp-bridge/ (WhatsApp Web linked by QR). Only plain text can be sent this way,
    so a paid template never applies here. Never logs the token or message bodies."""

    def __init__(self, settings: Settings, session=None, sleeper=time.sleep):
        if session is None:
            import requests
            session = requests.Session()
        self.s, self.session, self.sleep = settings, session, sleeper

    def send(self, payload: dict) -> SendResult:
        body = (payload.get("text") or {}).get("body") or ""
        to = str(payload.get("to") or "")
        if not body or not to:
            return SendResult(False, error="bridge can only send text", attempts=0)
        return self._post({"to": to, "text": body[:4096]})

    def send_file(self, to: str, f, caption: str = "") -> SendResult:
        """A chart picture or a PDF (api/whatsapp/reports.OutFile). The file is sent once and never stored."""
        import base64
        if not to or not f or not getattr(f, "data", None):
            return SendResult(False, error="nothing to send", attempts=0)
        media = {"mime": f.mime, "filename": f.name, "data": base64.b64encode(f.data).decode("ascii")}
        return self._post({"to": str(to), "text": (caption or "")[:1000], "media": media})

    def _post(self, body: dict) -> SendResult:
        url = self.s.bridge_url.rstrip("/") + "/send"
        headers = {"X-Bridge-Token": self.s.bridge_token, "Content-Type": "application/json"}
        last = SendResult(False, error="not attempted")
        for attempt in range(1, self.s.max_retries + 1):
            try:
                r = self.session.post(url, json=body, headers=headers,
                                      timeout=max(self.s.timeout_s, 60.0))  # the bridge paces sends on purpose
            except Exception as e:
                last = SendResult(False, error=type(e).__name__, retryable=True, attempts=attempt)
                log_event("bridge send transport error", level=40, attempt=attempt, error=type(e).__name__)
            else:
                if 200 <= r.status_code < 300:
                    try:
                        mid = str(r.json()["id"])
                    except Exception:
                        return SendResult(False, status_code=r.status_code, error="bridge gave no message id",
                                          attempts=attempt)
                    return SendResult(True, wamid=opaque_id(mid), status_code=r.status_code, attempts=attempt)
                retryable = r.status_code in RETRY_STATUS or r.status_code == 503
                try:
                    msg = str(r.json().get("error", ""))[:200]
                except Exception:
                    msg = f"HTTP {r.status_code}"
                last = SendResult(False, status_code=r.status_code, error=msg, retryable=retryable, attempts=attempt)
                log_event("bridge send rejected", level=40, status=r.status_code, attempt=attempt)
                if not retryable:
                    return last
            if attempt < self.s.max_retries:
                self.sleep(self.s.backoff_base_s * 2 ** (attempt - 1))
        return last

    def download_media(self, media_id: str):
        return None


class DryRunClient:
    """Used when WA_LIVE_SEND is off: nothing leaves the machine and nothing is marked as sent."""

    def send(self, payload: dict) -> SendResult:
        return SendResult(True, wamid=None, attempts=0, dry_run=True)

    def send_file(self, to: str, f, caption: str = "") -> SendResult:
        return SendResult(True, wamid=None, attempts=0, dry_run=True)

    def download_media(self, media_id: str):
        return None


def make_client(settings: Settings, session=None):
    live = settings.live_send and settings.credentials_ready()
    if not live:
        return DryRunClient()
    return BridgeClient(settings, session) if settings.is_bridge else WhatsAppClient(settings, session)
