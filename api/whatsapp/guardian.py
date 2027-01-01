"""Free-tier guardian: usage from verified rows, 80/90/100 % thresholds, and the send/queue decision.

Nothing here assumes what Meta charges. The allowance is an admin-configured cap (a conservative
self-imposed limit: every accepted outbound message counts). Free-form replies are allowed only
inside the customer-service window; outside it a paid template and paid messaging are required.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from kplib.log import log_event

from .config import RUNTIME_KEYS, Settings
from .store import Store, parse_iso

LIMIT, OUTSIDE_WINDOW = "LIMIT", "OUTSIDE_WINDOW"


@dataclass
class Policy:
    allowance: int
    warn_pct: int
    high_pct: int
    limit_pct: int
    allow_paid: bool
    auto_queue: bool
    limit_notice: bool
    reset_day: int


@dataclass
class Decision:
    allow: bool
    category: str = "service"   # service | template
    billable: bool = False
    reason: str = ""            # "" | LIMIT | OUTSIDE_WINDOW


def load_policy(settings: Settings, store: Store) -> Policy:
    """Environment defaults overridden by values the admin saved in the dashboard."""
    saved = store.all_settings()
    vals = {}
    for key, typ in RUNTIME_KEYS.items():
        v = saved.get(key, getattr(settings, key))
        vals[key] = typ(v)
    vals["reset_day"] = min(max(vals["reset_day"], 1), 28)
    vals["allowance"] = max(vals["allowance"], 0)
    return Policy(**vals)


def billing_period(now: datetime, reset_day: int = 1) -> tuple[datetime, datetime, str]:
    """[start, end) of the billing period containing `now` (UTC), resetting on `reset_day`."""
    now = now.astimezone(timezone.utc)
    y, m = now.year, now.month
    if now.day < reset_day:
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    start = datetime(y, m, reset_day, tzinfo=timezone.utc)
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return start, datetime(ny, nm, reset_day, tzinfo=timezone.utc), start.strftime("%Y-%m-%d")


class Guardian:
    def __init__(self, settings: Settings, store: Store):
        self.settings, self.store = settings, store

    def policy(self) -> Policy:
        return load_policy(self.settings, self.store)

    def usage(self, now: datetime) -> dict:
        """Verified usage for the current period, recalculated from stored rows each time."""
        p = self.policy()
        start, end, label = billing_period(now, p.reset_day)
        s = self.store.period_stats(start, end)
        cap = p.allowance * p.limit_pct / 100
        pct = round(100 * s["counted"] / p.allowance, 1) if p.allowance else 100.0
        level = ("exhausted" if s["counted"] >= cap else "high" if pct >= p.high_pct
                 else "warning" if pct >= p.warn_pct else "ok")
        rate = self.settings.rates.get("billable")
        return {"period": label, "period_start": start.isoformat(), "period_end": end.isoformat(),
                "allowance": p.allowance, "used": s["counted"], "remaining": max(int(cap) - s["counted"], 0),
                "usage_pct": pct, "level": level, "incoming": s["incoming"], "delivered": s["delivered"],
                "failed": s["failed"], "dry_run": s["dry_run"], "billable_estimate": s["billable"],
                "estimated_cost": None if rate is None else round(s["billable"] * float(rate), 4),
                "paid_messaging": p.allow_paid}

    def check_thresholds(self, now: datetime) -> list[int]:
        """Record and log each threshold the first time it is reached in a period. Returns new ones."""
        p, u = self.policy(), self.usage(now)
        new = []
        for pct, name in ((p.warn_pct, "warning"), (p.high_pct, "high-usage warning"),
                          (p.limit_pct, "free allowance exhausted")):
            if p.allowance and u["used"] * 100 >= p.allowance * pct and self.store.record_threshold(u["period"], pct, now):
                new.append(pct)
                log_event(f"usage threshold reached: {name}", level=40 if pct >= p.high_pct else 30,
                          period=u["period"], threshold=pct, used=u["used"], allowance=p.allowance)
        return new

    def sent_last_24h(self, now: datetime) -> int:
        return self.store.period_stats(now - timedelta(hours=24), now + timedelta(seconds=1))["counted"]

    def window_open(self, farmer: dict, now: datetime) -> bool:
        if self.settings.is_bridge:  # WhatsApp Web has no 24 hour rule; the daily cap protects the number instead
            return True
        last = parse_iso(farmer.get("last_inbound_at"))
        return bool(last) and now - last < timedelta(hours=self.settings.window_hours)

    def decide(self, farmer: dict, now: datetime) -> Decision:
        """May we call the WhatsApp API for this farmer now? A deny means: make no API call."""
        p = self.policy()
        if self.settings.is_bridge:
            # No Meta billing here, so no paid path. Two caps keep a linked number safe: monthly and daily.
            if self.usage(now)["level"] == "exhausted" or self.sent_last_24h(now) >= max(self.settings.daily_cap, 0):
                return Decision(False, reason=LIMIT)
            return Decision(True, "service", False)
        if not self.window_open(farmer, now):
            if p.allow_paid and self.settings.template_name:
                return Decision(True, "template", True)
            return Decision(False, reason=OUTSIDE_WINDOW)
        if self.usage(now)["level"] == "exhausted":
            return Decision(True, "service", True) if p.allow_paid else Decision(False, reason=LIMIT)
        return Decision(True, "service", False)
