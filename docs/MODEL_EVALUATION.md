# Model evaluation (horizon = 7 days)

Generated 2026-12-26 17:15:59 UTC on `sample_prices.csv` (**synthetic sample data**), models: naive, seasonal_naive, moving_avg_7, damped_trend, seasonal_damped, ridge_lag.

Method: rolling-origin back-test. Each origin trains only on data before it and is scored on the following 7 days (chronological split, no future data in training). Origins are spaced 7 days apart. Baseline = naive (last value). MAE/RMSE in rupees per quintal.

Best model by RMSE per series: {'naive': 20, 'damped_trend': 4}

| commodity    | market   | best_by_rmse   |   mae |   rmse |   mape |   naive_rmse |   rmse_gain_vs_naive_pct |   origins |
|:-------------|:---------|:---------------|------:|-------:|-------:|-------------:|-------------------------:|----------:|
| Cotton       | Achalpur | naive          | 43.62 |  56.17 |   0.61 |        56.17 |                     0    |        95 |
| Cotton       | Akola    | naive          | 44.8  |  57.54 |   0.66 |        57.54 |                     0    |        95 |
| Cotton       | Amravati | naive          | 43.23 |  55.07 |   0.62 |        55.07 |                     0    |        95 |
| Cotton       | Daryapur | naive          | 44.7  |  56.3  |   0.63 |        56.3  |                     0    |        95 |
| Cotton       | Washim   | naive          | 43.99 |  57.54 |   0.64 |        57.54 |                     0    |        95 |
| Cotton       | Yavatmal | naive          | 46.51 |  59.15 |   0.64 |        59.15 |                     0    |        95 |
| Gram (Chana) | Achalpur | naive          | 36.82 |  47.05 |   0.6  |        47.05 |                     0    |        95 |
| Gram (Chana) | Akola    | naive          | 36.62 |  47.41 |   0.6  |        47.41 |                     0    |        95 |
| Gram (Chana) | Amravati | naive          | 35.75 |  45.29 |   0.56 |        45.29 |                     0    |        95 |
| Gram (Chana) | Daryapur | naive          | 38.86 |  49.26 |   0.62 |        49.26 |                     0    |        95 |
| Gram (Chana) | Washim   | naive          | 36.84 |  46.07 |   0.59 |        46.07 |                     0    |        95 |
| Gram (Chana) | Yavatmal | naive          | 38.17 |  48.94 |   0.6  |        48.94 |                     0    |        95 |
| Soyabean     | Achalpur | naive          | 27.47 |  37.27 |   0.61 |        37.27 |                     0    |        95 |
| Soyabean     | Akola    | naive          | 27.39 |  37.85 |   0.59 |        37.85 |                     0    |        95 |
| Soyabean     | Amravati | damped_trend   | 27.93 |  36.3  |   0.63 |        37.14 |                     2.27 |        95 |
| Soyabean     | Daryapur | damped_trend   | 27.03 |  35.26 |   0.62 |        36.46 |                     3.28 |        95 |
| Soyabean     | Washim   | damped_trend   | 27.86 |  36.44 |   0.62 |        36.89 |                     1.21 |        95 |
| Soyabean     | Yavatmal | damped_trend   | 28.23 |  37.2  |   0.66 |        38.14 |                     2.47 |        95 |
| Tur (Arhar)  | Achalpur | naive          | 47.65 |  61.84 |   0.52 |        61.84 |                     0    |        95 |
| Tur (Arhar)  | Akola    | naive          | 43.76 |  58.68 |   0.5  |        58.68 |                     0    |        95 |
| Tur (Arhar)  | Amravati | naive          | 45.62 |  60.47 |   0.53 |        60.47 |                     0    |        95 |
| Tur (Arhar)  | Daryapur | naive          | 44.71 |  58.51 |   0.51 |        58.51 |                     0    |        95 |
| Tur (Arhar)  | Washim   | naive          | 42.77 |  56.33 |   0.48 |        56.33 |                     0    |        95 |
| Tur (Arhar)  | Yavatmal | naive          | 44.03 |  58.38 |   0.49 |        58.38 |                     0    |        95 |

Interpretation: on synthetic data these numbers show the evaluation pipeline works. They are not evidence of real-world forecast skill.