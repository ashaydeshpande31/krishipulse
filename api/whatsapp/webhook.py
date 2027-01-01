"""Meta WhatsApp Cloud API webhook helpers: verification, signature check, payload parsing."""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

MAX_TEXT = 1000
PHONE_RE = re.compile(r"^\d{7,15}$")


@dataclass
class InboundMessage:
    wamid: str
    phone: str                 # digits only, from the signed webhook
    timestamp: datetime
    type: str                  # text | interactive | button | audio | other
    text: str = ""
    reply_id: str = ""         # id of a tapped button / list row
    media_id: str = ""
    phone_number_id: str = ""
    attachment: dict | None = None   # photo / PDF from the QR bridge; held in memory for one reply, never stored


@dataclass
class StatusUpdate:
    wamid: str
    status: str                # sent | delivered | read | failed
    timestamp: datetime
    recipient: str = ""
    error: str = ""


@dataclass
class Batch:
    messages: list = field(default_factory=list)
    statuses: list = field(default_factory=list)


def verify_challenge(params: dict, verify_token: str) -> str | None:
    """GET handshake: return the challenge to echo, or None if the request must be rejected."""
    if not verify_token:
        return None
    if params.get("hub.mode") != "subscribe":
        return None
    if not hmac.compare_digest(str(params.get("hub.verify_token", "")), verify_token):
        return None
    challenge = params.get("hub.challenge")
    return str(challenge) if challenge is not None else None


def sign(body: bytes, secret: str) -> str:
    """The header value Meta would send (used by tests and the local simulator)."""
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def verify_signature(body: bytes, header: str | None, app_secret: str) -> bool:
    """Constant-time check of X-Hub-Signature-256 over the raw request body."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    return hmac.compare_digest(sign(body, app_secret), header.strip())


def _ts(v) -> datetime:
    try:
        return datetime.fromtimestamp(int(v), tz=timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return datetime.now(timezone.utc)


def _clean(s) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(s or "")).strip()[:MAX_TEXT]


def _message(m: dict, phone_number_id: str):
    wamid, phone = str(m.get("id") or ""), str(m.get("from") or "")
    if not wamid or not PHONE_RE.match(phone):
        return None
    kind, base = m.get("type"), dict(wamid=wamid, phone=phone, timestamp=_ts(m.get("timestamp")),
                                     phone_number_id=phone_number_id)
    if kind == "text":
        return InboundMessage(type="text", text=_clean((m.get("text") or {}).get("body")), **base)
    if kind == "interactive":
        it = m.get("interactive") or {}
        sel = it.get("button_reply") or it.get("list_reply") or {}
        return InboundMessage(type="interactive", text=_clean(sel.get("title")), reply_id=_clean(sel.get("id")), **base)
    if kind == "button":
        b = m.get("button") or {}
        return InboundMessage(type="button", text=_clean(b.get("text")), reply_id=_clean(b.get("payload")), **base)
    if kind == "audio":
        return InboundMessage(type="audio", media_id=_clean((m.get("audio") or {}).get("id")), **base)
    return InboundMessage(type="other", **base)


def parse_payload(data) -> Batch:
    """Extract messages and delivery statuses; malformed parts are skipped, never raised."""
    batch = Batch()
    if not isinstance(data, dict) or data.get("object") != "whatsapp_business_account":
        return batch
    for entry in data.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            value = change.get("value") if isinstance(change, dict) else None
            if not isinstance(value, dict):
                continue
            pnid = str((value.get("metadata") or {}).get("phone_number_id") or "")
            for m in value.get("messages") or []:
                msg = _message(m, pnid) if isinstance(m, dict) else None
                if msg:
                    batch.messages.append(msg)
            for s in value.get("statuses") or []:
                if not isinstance(s, dict) or not s.get("id") or s.get("status") not in ("sent", "delivered", "read", "failed"):
                    continue
                err = (s.get("errors") or [{}])[0] or {}
                batch.statuses.append(StatusUpdate(
                    wamid=str(s["id"]), status=s["status"], timestamp=_ts(s.get("timestamp")),
                    recipient=str(s.get("recipient_id") or ""),
                    error=_clean(f"{err.get('code', '')} {err.get('title', '')}") if err else ""))
    return batch
