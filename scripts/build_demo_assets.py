"""Build small CSVs the Streamlit app falls back to when Databricks is not connected.

Usage:  python scripts/build_demo_assets.py [--input data/sample_prices.csv]
Writes: app/demo_prices.csv, app/demo_forecasts.csv, app/demo_advisories.csv
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from kp_core import clean_prices, forecast_all, template_summary  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "data" / "sample_prices.csv"))
    args = ap.parse_args()

    clean = clean_prices(pd.read_csv(args.input))
    forecasts, _, facts = forecast_all(clean)

    cutoff = clean["date"].max() - pd.Timedelta(days=120)
    prices = clean[clean["date"] >= cutoff].groupby(["commodity", "market", "date"],
                                                    as_index=False)["modal_price"].mean()
    summaries = [template_summary(r.commodity, r.market, r.last_price, r.change_pct, r.action)
                 for r in facts.itertuples()]
    facts["summary_en"] = [s[0] for s in summaries]
    facts["summary_mr"] = [s[1] for s in summaries]
    facts["generated_by"] = "template"

    out = ROOT / "app"
    prices.to_csv(out / "demo_prices.csv", index=False)
    forecasts.to_csv(out / "demo_forecasts.csv", index=False)
    facts.to_csv(out / "demo_advisories.csv", index=False)
    print(f"Wrote demo assets to {out} ({len(prices):,} price rows, {len(facts)} advisories)")
