"""Alerts (P9): price thresholds, significant movement, unusual arrivals, daily summary.

Alerts are computed from real data only. De-duplication: each alert has a stable key that includes
the data date, so the same condition is not re-sent for the same day. Delivery is optional
(webhook); a failed delivery is NOT marked as sent, so it is retried on the next run.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .arrivals import daily_arrivals, detect_unusual, has_arrivals
from .log import log_event

KINDS = ("above", "below", "move", "arrival")


@dataclass(frozen=True)
class Rule:
    kind: str
    crop: str
    market: str
    threshold: float = 0.0  # price in Rs for above/below; percent for move

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"unknown alert kind: {self.kind}")
        if self.kind in ("above", "below") and self.threshold <= 0:
            raise ValueError("price threshold must be positive")
        if self.kind == "move" and not (0 < self.threshold <= 100):
            raise ValueError("movement threshold must be between 0 and 100 percent")


@dataclass(frozen=True)
class Alert:
    key: str
    kind: str
    crop: str
    market: str
    data_date: str
    message_en: str
    message_mr: str


def _series(prices, crop, market):
    d = prices[(prices["commodity"] == crop) & (prices["market"] == market)]
    return d.groupby("date")["modal_price"].mean().sort_index()


def evaluate_rules(rules, prices: pd.DataFrame, arrivals: pd.DataFrame | None = None, move_days: int = 7):
    out = []
    for r in rules:
        if r.kind == "arrival":
            if not has_arrivals(arrivals):
                continue  # no arrival data: no alert, never a made-up one
            flagged = detect_unusual(daily_arrivals(arrivals, r.crop, r.market))
            if flagged.empty:
                continue
            last = flagged.iloc[-1]
            day = pd.Timestamp(last["date"]).date().isoformat()
            if (pd.Timestamp(day) < pd.Timestamp(arrivals["date"].max()) - pd.Timedelta(days=3)):
                continue  # not recent
            word_en, word_mr = ("higher", "जास्त") if last["robust_z"] > 0 else ("lower", "कमी")
            out.append(Alert(f"arrival|{r.crop}|{r.market}|{day}", "arrival", r.crop, r.market, day,
                             f"Unusual arrivals at {r.market} for {r.crop} on {day}: {last['value']:,.0f} quintals, {word_en} than the recent normal (~{last['baseline']:,.0f}).",
                             f"{r.market} येथे {r.crop} ची आवक {day} रोजी असामान्य: {last['value']:,.0f} क्विंटल, अलीकडील सामान्य पातळी (~{last['baseline']:,.0f}) पेक्षा {word_mr}."))
            continue
        s = _series(prices, r.crop, r.market)
        if s.empty:
            continue
        day, last = s.index[-1].date().isoformat(), float(s.iloc[-1])
        if r.kind in ("above", "below"):
            hit = last >= r.threshold if r.kind == "above" else last <= r.threshold
            if hit:
                en_w, mr_w = ("reached or crossed above", "किंवा त्यापेक्षा जास्त झाला") if r.kind == "above" else ("fell to or below", "किंवा त्यापेक्षा कमी झाला")
                out.append(Alert(f"{r.kind}|{r.crop}|{r.market}|{r.threshold:g}|{day}", r.kind, r.crop, r.market, day,
                                 f"{r.crop} at {r.market} {en_w} your ₹{r.threshold:,.0f} threshold: ₹{last:,.0f}/quintal on {day}.",
                                 f"{r.market} येथे {r.crop} चा भाव तुमच्या ₹{r.threshold:,.0f} मर्यादेपर्यंत {mr_w}: {day} रोजी ₹{last:,.0f}/क्विंटल."))
        elif r.kind == "move" and len(s) > move_days:
            prev = float(s.iloc[-1 - move_days])
            chg = (last - prev) / prev * 100
            if abs(chg) >= r.threshold:
                en_d, mr_d = ("rose", "वाढला") if chg > 0 else ("fell", "घसरला")
                out.append(Alert(f"move|{r.crop}|{r.market}|{r.threshold:g}|{day}", "move", r.crop, r.market, day,
                                 f"{r.crop} at {r.market} {en_d} {abs(chg):.1f}% over {move_days} days (₹{prev:,.0f} to ₹{last:,.0f}).",
                                 f"{r.market} येथे {r.crop} चा भाव {move_days} दिवसांत {abs(chg):.1f}% {mr_d} (₹{prev:,.0f} वरून ₹{last:,.0f})."))
    return out


class AlertState:
    """Remembers which alert keys were already delivered (JSON file)."""

    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.sent: set[str] = set()
        if self.path and self.path.exists():
            try:
                self.sent = set(json.loads(self.path.read_text(encoding="utf-8")))
            except ValueError:
                self.sent = set()

    def filter_new(self, alerts):
        return [a for a in alerts if a.key not in self.sent]

    def mark_sent(self, alerts):
        self.sent.update(a.key for a in alerts)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(sorted(self.sent)), encoding="utf-8")


def dispatch(alerts, poster, state: AlertState):
    """Send each new alert via poster(alert). Failures are logged and left unsent (retried later)."""
    sent, failed = [], []
    for a in state.filter_new(alerts):
        try:
            poster(a)
            sent.append(a)
        except Exception as e:
            log_event("alert delivery failed", level=40, key=a.key, error=type(e).__name__)
            failed.append(a)
    state.mark_sent(sent)
    return sent, failed


def daily_summary(advisories: pd.DataFrame, crops=None, markets=None) -> tuple[str, str]:
    d = advisories
    if crops:
        d = d[d["commodity"].isin(crops)]
    if markets:
        d = d[d["market"].isin(markets)]
    if d.empty:
        return "No market data available for your selection.", "तुमच्या निवडीसाठी बाजार माहिती उपलब्ध नाही."
    day = str(d["last_date"].max())[:10]
    en = [f"KrishiPulse market summary (data as of {day}):"]
    mr = [f"कृषीपल्स बाजार सारांश ({day} पर्यंतची माहिती):"]
    for r in d.sort_values(["commodity", "market"]).itertuples():
        en.append(f"- {r.commodity}, {r.market}: ₹{r.last_price:,.0f}/quintal; 7-day estimate {r.change_pct:+.1f}%.")
        mr.append(f"- {r.commodity}, {r.market}: ₹{r.last_price:,.0f}/क्विंटल; ७ दिवसांचा अंदाज {r.change_pct:+.1f}%.")
    en.append("Indicative estimates, not financial advice.")
    mr.append("हे अंदाज केवळ माहितीसाठी आहेत.")
    return "\n".join(en), "\n".join(mr)
