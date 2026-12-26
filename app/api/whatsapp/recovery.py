"""Queue recovery: answer saved questions when the guardian allows, oldest first, never twice.

Rules (from the brief):
- Nothing is sent while the guardian says no. If the free allowance is exhausted the loop stops at once:
  no repeated API calls.
- A monthly reset does NOT make old questions eligible by itself. Outside the 24-hour customer-service
  window a free-form reply is not allowed, so those questions stay queued (or need paid templates).
- Old questions expire; if the farmer has asked something newer, the old one is marked superseded.
- One reply per question: the outbound row is unique per inbound message.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from . import store as S
from .guardian import LIMIT
from .store import iso, parse_iso


def recover_queue(proc, responder, now: datetime, sleeper=time.sleep) -> dict:
    """Process the oldest queued questions. Returns counts for the admin page."""
    s, store, guardian = proc.s, proc.store, proc.guardian
    out = {"answered": 0, "kept_outside_window": 0, "expired": 0, "superseded": 0, "stopped_at_limit": False,
           "skipped": ""}
    if not guardian.policy().auto_queue:
        out["skipped"] = "automatic queue processing is off"
        return out
    rows = store.list_inbound(S.QUEUED_STATUSES, limit=s.queue_batch, newest_first=False)
    for row in rows:
        received = parse_iso(row["received_at"])
        farmer = store.get_farmer(row["farmer_id"])
        if farmer is None or farmer["opted_out"]:
            store.set_inbound(row["wamid"], status=S.OPTED_OUT, processed_at=iso(now))
            continue
        if now - received > timedelta(hours=s.queue_max_age_hours):
            store.set_inbound(row["wamid"], status=S.EXPIRED, processed_at=iso(now),
                              error="question is older than the allowed queue age")
            out["expired"] += 1
            continue
        newer = [r for r in store.list_inbound(farmer=farmer["id"], limit=50, newest_first=True)
                 if r["received_at"] > row["received_at"] and r["status"] not in S.QUEUED_STATUSES]
        if newer:
            store.set_inbound(row["wamid"], status=S.SUPERSEDED, processed_at=iso(now),
                              error="the farmer asked again later")
            out["superseded"] += 1
            continue
        decision = guardian.decide(farmer, now)
        if not decision.allow:
            if decision.reason == LIMIT:
                out["stopped_at_limit"] = True
                break  # no API call, no further attempts
            out["kept_outside_window"] += 1
            continue
        lang = row["language"] or farmer["language"]
        body = responder(farmer, row["text"], lang, now)
        res = proc._deliver(farmer, row["wamid"], body, "reply", decision, now)
        if res in (S.ANSWERED, "ANSWERED_DRY_RUN"):
            out["answered"] += 1
        sleeper(s.send_interval_s)
    guardian.check_thresholds(now)
    return out
