"""Data and controls for the Streamlit "WhatsApp Assistant" page and the /admin API.

Everything shown is read from the stored rows. Farmer phone numbers are never returned: farmers are
shown by a short pseudonymous id. Message text is shown only truncated, and exports leave it out
unless asked.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime

from . import store as S
from .config import RUNTIME_KEYS, Settings
from .guardian import Guardian
from .store import iso

SHORT = 8


def short_id(fid: str) -> str:
    return (fid or "")[:SHORT]


def _clip(text: str, n: int = 80) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def connection(settings: Settings) -> dict:
    ready = settings.credentials_ready()
    live = settings.live_send and ready
    if settings.is_bridge:
        return {"credentials_set": ready, "live_send": settings.live_send, "transport": "bridge",
                "mode": "LIVE via QR bridge (WhatsApp Web, unofficial)" if live
                else "DRY RUN (nothing is sent to WhatsApp)",
                "live": live, "signature_check": "bridge token required"}
    return {"credentials_set": ready, "live_send": settings.live_send, "transport": "meta",
            "mode": "LIVE" if live else "DRY RUN (nothing is sent to WhatsApp)",
            "live": live, "signature_check": "required" if not settings.allow_unsigned else "OFF (development only)"}


def snapshot(settings: Settings, store: S.Store, now: datetime) -> dict:
    g = Guardian(settings, store)
    usage, policy = g.usage(now), g.policy()
    counts = store.status_counts()
    queued = store.list_inbound(S.QUEUED_STATUSES, limit=100)
    failed = store.list_outbound([S.FAILED], limit=50, newest_first=True)
    farmers = store.list_farmers()
    inbound = store.list_inbound(limit=15, newest_first=True)
    outbound = store.list_outbound(limit=15, newest_first=True)
    convo = sorted(
        [{"time": r["received_at"], "farmer": short_id(r["farmer_id"]), "direction": "in", "text": _clip(r["text"]),
          "status": r["status"]} for r in inbound]
        + [{"time": r["created_at"], "farmer": short_id(r["farmer_id"]), "direction": "out",
            "text": _clip(r["text"]), "status": r["status"]} for r in outbound], key=lambda x: x["time"], reverse=True)[:20]
    last_in = store.list_inbound(limit=1, newest_first=True)
    return {
        "connection": connection(settings), "usage": usage,
        "policy": {k: getattr(policy, k) for k in RUNTIME_KEYS},
        "thresholds_reached": store.threshold_events(usage["period"]),
        "counts": counts,
        "queued": [{"wamid": r["wamid"], "farmer": short_id(r["farmer_id"]), "status": r["status"],
                    "language": r["language"], "received_at": r["received_at"], "question": _clip(r["text"])}
                   for r in queued],
        "failed": [{"id": r["id"], "farmer": short_id(r["farmer_id"]), "created_at": r["created_at"],
                    "attempts": r["attempts"], "error": _clip(r["error"], 100)} for r in failed],
        "farmers": {"total": len(farmers), "active": sum(1 for f in farmers if not f["opted_out"]),
                    "opted_out": sum(1 for f in farmers if f["opted_out"])},
        "alerts": len(store.list_rules()), "conversations": convo,
        "last_incoming_at": last_in[0]["received_at"] if last_in else None,
        "daily": store.daily_counts()[-14:],
    }


def set_policy(store: S.Store, **values) -> dict:
    """Save admin-editable guardian settings. Unknown keys and bad values are rejected."""
    saved = {}
    for k, v in values.items():
        if k not in RUNTIME_KEYS:
            raise ValueError(f"unknown setting: {k}")
        typ = RUNTIME_KEYS[k]
        val = typ(v)
        if typ is int and val < 0:
            raise ValueError(f"{k} must not be negative")
        store.set_setting(k, val)
        saved[k] = val
    return saved


def cancel_queued(store: S.Store, wamid: str) -> bool:
    row = store.get_inbound(wamid)
    if not row or row["status"] not in S.QUEUED_STATUSES:
        return False
    store.set_inbound(wamid, status=S.CANCELLED, error="cancelled by admin")
    return True


def retry_failed(store: S.Store, outbound_id: int) -> bool:
    """Put a failed reply's question back in the queue. It is answered only if the guardian allows it
    (allowance, 24-hour window). Nothing is sent here."""
    out = store.get_outbound(outbound_id)
    if not out or out["status"] != S.FAILED or not out.get("in_reply_to"):
        return False
    store.delete_outbound(outbound_id)
    store.set_inbound(out["in_reply_to"], status=S.QUEUED_LIMIT, error="retry requested by admin")
    return True


def erase_farmer(store: S.Store, fid: str) -> None:
    store.delete_farmer(fid)


def export_logs_csv(store: S.Store, include_text: bool = False) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["direction", "time", "farmer", "type_or_kind", "status", "language", "attempts", "error", "text"])
    for r in store.list_inbound(limit=100000):
        w.writerow(["in", r["received_at"], short_id(r["farmer_id"]), r["msg_type"], r["status"], r["language"], r["retries"],
                    _clip(r["error"], 120), r["text"] if include_text else ""])
    for r in store.list_outbound(limit=100000):
        w.writerow(["out", r["created_at"], short_id(r["farmer_id"]), r["kind"], r["status"], "", r["attempts"],
                    _clip(r["error"], 120), r["text"] if include_text else ""])
    return buf.getvalue()


def iso_now(now: datetime) -> str:
    return iso(now)
