"""Data-quality checks for the Bronze -> Silver -> Gold pipeline (P10)."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

ACTIONS = {"WAIT", "SELL_NOW", "HOLD"}
CONFIDENCE = {"high", "medium", "low"}


@dataclass
class QualityReport:
    title: str
    checks: list = field(default_factory=list)  # (name, status, detail) status in pass|warn|fail

    def add(self, name, status, detail=""):
        self.checks.append((name, status, detail))

    @property
    def passed(self) -> bool:
        return not any(s == "fail" for _, s, _ in self.checks)

    def counts(self):
        return {s: sum(1 for _, x, _ in self.checks if x == s) for s in ("pass", "warn", "fail")}

    def to_markdown(self) -> str:
        icon = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}
        lines = [f"### {self.title}", "", "| Check | Result | Detail |", "|---|---|---|"]
        lines += [f"| {n} | {icon[s]} | {d} |" for n, s, d in self.checks]
        return "\n".join(lines)


def validate_prices(df: pd.DataFrame, known_crops=None, known_markets=None, ingested_at=None,
                    max_gap_days: int = 7) -> QualityReport:
    r = QualityReport("Silver: prices_clean")
    r.add("row count", "pass" if len(df) else "fail", f"{len(df):,} rows")
    if df.empty:
        return r
    key = [c for c in ("date", "market", "commodity", "variety") if c in df.columns]
    dup = int(df.duplicated(subset=key).sum())
    r.add("duplicate records", "pass" if dup == 0 else "fail", f"{dup} duplicates on {key}")
    bad = int((~(pd.to_numeric(df["modal_price"], errors="coerce") > 0)).sum())
    r.add("modal price > 0", "pass" if bad == 0 else "fail", f"{bad} invalid")
    if {"min_price", "max_price"} <= set(df.columns):
        mm = df.dropna(subset=["min_price", "max_price"])
        viol = int(((mm["min_price"] > mm["modal_price"]) | (mm["modal_price"] > mm["max_price"])).sum())
        r.add("min <= modal <= max", "pass" if viol == 0 else "warn", f"{viol} violations of {len(mm):,} rows")
    else:
        r.add("min <= modal <= max", "warn", "min/max columns not present")
    if known_crops is not None:
        unk = sorted(set(df["commodity"]) - set(known_crops))
        r.add("crop identifiers", "pass" if not unk else "fail", f"unknown: {unk}" if unk else "all known")
    if known_markets is not None:
        unk = sorted(set(df["market"]) - set(known_markets))
        r.add("mandi identifiers", "pass" if not unk else "fail", f"unknown: {unk}" if unk else "all known")
    missing, worst = 0, ("", 0)
    for (c, m), g in df.groupby(["commodity", "market"]):
        days = pd.to_datetime(g["date"]).dt.normalize().drop_duplicates().sort_values()
        full = pd.date_range(days.min(), days.max(), freq="D")
        gap = len(full) - len(days)
        missing += gap
        if gap > worst[1]:
            worst = (f"{c}/{m}", gap)
    longest = _longest_gap(df)
    status = "pass" if missing == 0 else ("warn" if longest <= max_gap_days else "fail")
    r.add("missing dates", status, f"{missing} missing days in total; longest gap {longest} days"
          + (f"; most affected {worst[0]}" if worst[1] else ""))
    last = pd.to_datetime(df["date"]).max()
    r.add("latest data date", "pass", str(last.date()))
    r.add("ingestion timestamp", "pass" if ingested_at else "warn", str(ingested_at) if ingested_at else "not recorded")
    return r


def _longest_gap(df) -> int:
    best = 0
    for _, g in df.groupby(["commodity", "market"]):
        d = pd.to_datetime(g["date"]).dt.normalize().drop_duplicates().sort_values()
        if len(d) > 1:
            best = max(best, int(d.diff().dt.days.max()) - 1)
    return best


def silver_reconciliation(raw: pd.DataFrame, clean: pd.DataFrame) -> QualityReport:
    """Bronze (raw rows) -> Silver (clean rows): every dropped row must be accounted for."""
    r = QualityReport("Bronze -> Silver reconciliation")
    n_raw, n_clean = len(raw), len(clean)
    r.add("rows in / out", "pass" if n_clean <= n_raw else "fail", f"{n_raw:,} raw -> {n_clean:,} clean")
    dropped = n_raw - n_clean
    rate = dropped / n_raw * 100 if n_raw else 0
    r.add("dropped share", "pass" if rate < 5 else "warn", f"{dropped:,} rows ({rate:.1f}%)")
    r.add("no negative/zero prices after cleaning", "pass" if (clean["modal_price"] > 0).all() else "fail", "")
    r.add("no null dates after cleaning", "pass" if clean["date"].notna().all() else "fail", "")
    return r


def validate_gold(advisories: pd.DataFrame, forecasts: pd.DataFrame, horizon: int = 7) -> QualityReport:
    r = QualityReport("Gold: forecasts and advisories")
    r.add("advisory rows", "pass" if len(advisories) else "fail", f"{len(advisories)} rows")
    bad_a = int((~advisories["action"].isin(ACTIONS)).sum()) if len(advisories) else 0
    r.add("valid action codes", "pass" if bad_a == 0 else "fail", f"{bad_a} invalid")
    bad_c = int((~advisories["confidence"].isin(CONFIDENCE)).sum()) if len(advisories) else 0
    r.add("valid confidence levels", "pass" if bad_c == 0 else "fail", f"{bad_c} invalid")
    if len(forecasts):
        order = int(((forecasts["lower"] > forecasts["yhat"] + 1e-6) | (forecasts["yhat"] > forecasts["upper"] + 1e-6)).sum())
        r.add("lower <= forecast <= upper", "pass" if order == 0 else "fail", f"{order} violations")
        per = forecasts.groupby(["commodity", "market"]).size()
        r.add("forecast length per series", "pass" if (per == horizon).all() else "warn",
              f"expected {horizon}, found {sorted(int(x) for x in per.unique())}")
        pairs_a = set(zip(advisories["commodity"], advisories["market"]))
        pairs_f = set(per.index)
        r.add("every advisory has a forecast", "pass" if pairs_a <= pairs_f else "fail",
              f"{len(pairs_a - pairs_f)} missing")
        calc = (advisories["predicted_price"] - advisories["last_price"]) / advisories["last_price"] * 100
        off = int(((calc - advisories["change_pct"]).abs() > 0.05).sum())
        r.add("change_pct consistent with prices", "pass" if off == 0 else "fail", f"{off} inconsistent")
    else:
        r.add("forecast rows", "fail", "empty")
    return r
