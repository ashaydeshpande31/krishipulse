"""Run the data-quality checks and write docs/DATA_QUALITY.md.

Usage: python scripts/data_quality_report.py [--input data/sample_prices.csv]
"""
import argparse
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "src")]
from kp_core import clean_prices  # noqa: E402
from kplib import quality as Q  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "data" / "sample_prices.csv"))
    a = ap.parse_args()
    raw = pd.read_csv(a.input)
    clean = clean_prices(raw)
    adv = pd.read_csv(ROOT / "app" / "demo_advisories.csv")
    fc = pd.read_csv(ROOT / "app" / "demo_forecasts.csv")
    stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    reports = [Q.silver_reconciliation(raw, clean),
               Q.validate_prices(clean, known_crops=set(clean["commodity"]), known_markets=set(clean["market"]), ingested_at=stamp),
               Q.validate_gold(adv, fc)]
    body = "\n\n".join(r.to_markdown() for r in reports)
    md = (f"# Data quality report\n\nGenerated {stamp} for `{Path(a.input).name}`.\n\n"
          "**Note:** the sample file is synthetic. This report shows the checks work and what they found; it says nothing about real mandi data quality.\n\n"
          f"{body}\n")
    (ROOT / "docs" / "DATA_QUALITY.md").write_text(md, encoding="utf-8")
    print(md)
    sys.exit(0 if all(r.passed for r in reports) else 1)
