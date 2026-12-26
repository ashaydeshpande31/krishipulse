# Data quality report

Generated 2026-12-26 17:15:54 UTC for `sample_prices.csv`.

**Note:** the sample file is synthetic. This report shows the checks work and what they found; it says nothing about real mandi data quality.

### Bronze -> Silver reconciliation

| Check | Result | Detail |
|---|---|---|
| rows in / out | PASS | 14,402 raw -> 14,402 clean |
| dropped share | PASS | 0 rows (0.0%) |
| no negative/zero prices after cleaning | PASS |  |
| no null dates after cleaning | PASS |  |

### Silver: prices_clean

| Check | Result | Detail |
|---|---|---|
| row count | PASS | 14,402 rows |
| duplicate records | PASS | 0 duplicates on ['date', 'market', 'commodity', 'variety'] |
| modal price > 0 | PASS | 0 invalid |
| min <= modal <= max | PASS | 0 violations of 14,402 rows |
| crop identifiers | PASS | all known |
| mandi identifiers | PASS | all known |
| missing dates | WARN | 3117 missing days in total; longest gap 3 days; most affected Tur (Arhar)/Yavatmal |
| latest data date | PASS | 2026-12-19 |
| ingestion timestamp | PASS | 2026-12-26 17:15:54 UTC |

### Gold: forecasts and advisories

| Check | Result | Detail |
|---|---|---|
| advisory rows | PASS | 48 rows |
| valid action codes | PASS | 0 invalid |
| valid confidence levels | PASS | 0 invalid |
| lower <= forecast <= upper | PASS | 0 violations |
| forecast length per series | WARN | expected 7, found [21] |
| every advisory has a forecast | PASS | 0 missing |
| change_pct consistent with prices | PASS | 0 inconsistent |
