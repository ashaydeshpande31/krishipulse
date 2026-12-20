"""Generate realistic SYNTHETIC mandi prices for the Amravati region.

Use this for development, tests and demos. Replace with real Agmarknet data
for the final run (see README). Output columns match Agmarknet reports.

Usage:  python scripts/generate_sample_data.py [--out data/sample_prices.csv] [--end 2026-12-19]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

MARKETS = [("Amravati", "Amravati"), ("Achalpur", "Amravati"), ("Daryapur", "Amravati"),
           ("Akola", "Akola"), ("Yavatmal", "Yavatmal"), ("Washim", "Washim")]
# commodity: (variety, base price Rs/quintal, annual seasonality amplitude)
CROPS = {"Cotton": ("Medium Staple", 7200, 0.05),
         "Soyabean": ("Yellow", 4600, 0.07),
         "Tur (Arhar)": ("Tur", 7800, 0.06),
         "Gram (Chana)": ("Desi", 5800, 0.05)}


def build(end: str, days: int = 730, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(end=end, periods=days, freq="D")
    rows = []
    for commodity, (variety, base, amp) in CROPS.items():
        # Shared national-level price trend for the crop (random walk).
        trend = np.cumsum(rng.normal(0, base * 0.0035, days))
        phase = rng.uniform(0, 2 * np.pi)
        season = base * amp * np.sin(2 * np.pi * np.arange(days) / 365 + phase)
        for market, district in MARKETS:
            offset = rng.normal(0, base * 0.02)
            local = np.cumsum(rng.normal(0, base * 0.0012, days))
            price = np.maximum(base + trend + season + offset + local, base * 0.5)
            for i, d in enumerate(dates):
                if d.dayofweek == 6 or rng.random() < 0.04:  # Sunday / random closure
                    continue
                modal = round(float(price[i]) / 5) * 5
                rows.append({"State": "Maharashtra", "District": district, "Market": market,
                             "Commodity": commodity, "Variety": variety,
                             "Arrival_Date": d.strftime("%d/%m/%Y"),
                             "Min_Price": modal - 150, "Max_Price": modal + 200,
                             "Modal_Price": modal})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/sample_prices.csv")
    ap.add_argument("--end", default="2026-12-19")
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df = build(args.end)
    df.to_csv(out, index=False)
    print(f"Wrote {len(df):,} rows to {out}")
