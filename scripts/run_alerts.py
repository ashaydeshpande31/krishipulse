"""Scheduled alert job (run daily, e.g. as a Databricks Job or Windows Task Scheduler task).

  python scripts/run_alerts.py --rules docs/alert_rules.example.json [--dry-run]

Delivery is optional: set KP_ALERT_WEBHOOK_URL to POST each new alert as JSON. Without it, alerts are
only printed. Alerts already delivered are remembered in --state, so nothing is sent twice. A failed
delivery is not remembered and is retried on the next run.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "src")]
from kplib import alerts as AL  # noqa: E402
from kplib.data import load_bundle  # noqa: E402


def make_poster(url: str):
    import requests

    def post(alert):
        r = requests.post(url, json={"text": alert.message_en, "text_mr": alert.message_mr, "key": alert.key}, timeout=10)
        r.raise_for_status()
    return post


def main(argv=None, bundle=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules", required=True)
    ap.add_argument("--state", default=str(ROOT / ".krishipulse" / "alert_state.json"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    rules = [AL.Rule(**r) for r in json.loads(Path(a.rules).read_text(encoding="utf-8"))]
    b = bundle or load_bundle()
    found = AL.evaluate_rules(rules, b.prices, b.arrivals)
    state = AL.AlertState(a.state)
    new = state.filter_new(found)
    print(f"{len(rules)} rules, {len(found)} triggered, {len(new)} new.")
    for al in new:
        print(" -", al.message_en)
    url = os.getenv("KP_ALERT_WEBHOOK_URL")
    if a.dry_run or not url:
        print("No delivery (dry run or KP_ALERT_WEBHOOK_URL not set).")
        return 0
    sent, failed = AL.dispatch(found, make_poster(url), state)
    print(f"Delivered {len(sent)}, failed {len(failed)} (failed ones will be retried).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
