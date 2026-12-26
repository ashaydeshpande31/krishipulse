"""Alerts and daily summaries. Proactive messages are the easiest way to waste a free allowance,
so they are strictly limited:

- only to farmers who have not opted out and who set the alert or summary themselves;
- only when the guardian allows a free-form message right now (inside the 24-hour window, under the
  allowance, and not billable); otherwise nothing is sent and the alert stays eligible for later;
- at most `max_proactive_per_day` per farmer; one alert per condition per data day (de-duplicated);
- a failed send releases the de-duplication key so the alert is tried again later.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from kplib import alerts as kalerts

from . import store as S
from .config import MR


def _rules_for(store, fid):
    out = []
    for r in store.list_rules(fid):
        try:
            out.append(kalerts.Rule(r["kind"], r["crop"], r["market"], float(r["threshold"])))
        except ValueError:
            continue
    return out


def send_alerts(proc, bundle, now: datetime) -> dict:
    store, guardian, s = proc.store, proc.guardian, proc.s
    res = {"sent": 0, "skipped_not_free": 0, "skipped_daily_limit": 0, "failed": 0}
    for f in store.list_farmers():
        if f["opted_out"]:
            continue
        rules = _rules_for(store, f["id"])
        if not rules:
            continue
        for a in kalerts.evaluate_rules(rules, bundle.prices, bundle.arrivals):
            if store.proactive_count(f["id"], now - timedelta(days=1)) >= s.max_proactive_per_day:
                res["skipped_daily_limit"] += 1
                break
            decision = guardian.decide(store.get_farmer(f["id"]), now)
            if not decision.allow or decision.billable:
                res["skipped_not_free"] += 1
                continue  # not claimed: it stays eligible when sending becomes free
            if not store.claim_alert(f["id"], a.key, now):
                continue  # already handled for this data day
            body = a.message_mr if f["language"] == MR else a.message_en
            if bundle.synthetic:
                body += "\n⚠️ Demo data (synthetic)." if f["language"] != MR else "\n⚠️ डेमो माहिती (कृत्रिम)."
            status = proc._deliver(store.get_farmer(f["id"]), None, body, "alert", decision, now)
            if status == S.SEND_FAILED:
                store.release_alert(f["id"], a.key)
                res["failed"] += 1
            else:
                res["sent"] += 1
    return res


def send_summaries(proc, bundle, now: datetime) -> dict:
    store, guardian, s = proc.store, proc.guardian, proc.s
    res = {"sent": 0, "skipped_not_free": 0, "skipped_daily_limit": 0, "failed": 0}
    for f in store.list_farmers():
        if f["opted_out"] or not f["daily_summary"]:
            continue
        if store.proactive_count(f["id"], now - timedelta(days=1)) >= s.max_proactive_per_day:
            res["skipped_daily_limit"] += 1
            continue
        decision = guardian.decide(store.get_farmer(f["id"]), now)
        if not decision.allow or decision.billable:
            res["skipped_not_free"] += 1
            continue
        en, mr = kalerts.daily_summary(bundle.advisories, f["crops"] or None, f["mandis"] or None)
        key = f"summary:{now.date().isoformat()}"
        if not store.claim_alert(f["id"], key, now):
            continue
        body = mr if f["language"] == MR else en
        status = proc._deliver(store.get_farmer(f["id"]), None, body, "summary", decision, now)
        if status == S.SEND_FAILED:
            store.release_alert(f["id"], key)
            res["failed"] += 1
        else:
            res["sent"] += 1
    return res
