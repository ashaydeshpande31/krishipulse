"""Build app/demo_history.csv (full daily history incl. min/max) used by the multi-page app's demo mode.

Usage: python scripts/build_extra_assets.py [--input data/sample_prices.csv]
The input is the project's SYNTHETIC sample data unless you pass a real export.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from kp_core import clean_prices  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "data" / "sample_prices.csv"))
    args = ap.parse_args()
    clean = clean_prices(pd.read_csv(args.input))
    cols = ["min_price", "max_price", "modal_price"]
    hist = clean.groupby(["commodity", "market", "date"], as_index=False)[cols].mean()
    hist[cols] = hist[cols].round(1)
    out = ROOT / "app" / "demo_history.csv"
    hist.to_csv(out, index=False)
    print(f"Wrote {out} ({len(hist):,} rows, {hist['date'].min().date()} to {hist['date'].max().date()})")
