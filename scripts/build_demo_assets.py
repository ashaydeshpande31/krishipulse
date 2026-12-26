"""Build small CSVs the Streamlit app falls back to when Databricks is not connected.

Usage:  python scripts/build_demo_assets.py [--input data/sample_prices.csv]
Writes: app/demo_prices.csv, demo_forecasts.csv, demo_advisories.csv,
        demo_model_scores.csv, demo_status.csv

Forecasts, advisories and model scores hold both horizons (7 and 14 days) in a `horizon`
column. The data is synthetic when it comes from data/sample_prices.csv.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from kp_core import (clean_prices, forecast_all, history_status,  # noqa: E402
                     template_summary)

HORIZONS = (7, 14)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "data" / "sample_prices.csv"))
    args = ap.parse_args()

    clean = clean_prices(pd.read_csv(args.input))
    all_fc, all_scores, all_facts, all_status = [], [], [], []
    for h in HORIZONS:
        forecasts, scores, facts = forecast_all(clean, horizon=h)
        summaries = [template_summary(r.commodity, r.market, r.last_price, r.change_pct,
                                      r.action, horizon=h) for r in facts.itertuples()]
        facts["summary_en"] = [s[0] for s in summaries]
        facts["summary_mr"] = [s[1] for s in summaries]
        facts["generated_by"] = "template"
        all_fc.append(forecasts)
        all_scores.append(scores)
        all_facts.append(facts)
        all_status.append(history_status(clean, horizon=h))

    cutoff = clean["date"].max() - pd.Timedelta(days=120)
    prices = clean[clean["date"] >= cutoff].groupby(["commodity", "market", "date"],
                                                    as_index=False)["modal_price"].mean()
    out = ROOT / "app"
    prices.to_csv(out / "demo_prices.csv", index=False)
    pd.concat(all_fc, ignore_index=True).to_csv(out / "demo_forecasts.csv", index=False)
    pd.concat(all_facts, ignore_index=True).to_csv(out / "demo_advisories.csv", index=False)
    pd.concat(all_scores, ignore_index=True).to_csv(out / "demo_model_scores.csv", index=False)
    pd.concat(all_status, ignore_index=True).to_csv(out / "demo_status.csv", index=False)
    print(f"Wrote demo assets to {out} ({len(prices):,} price rows, "
          f"{sum(len(f) for f in all_facts)} advisories for horizons {HORIZONS})")
