"""Pure helpers for app.py (no Streamlit, no Databricks) so they can be unit-tested.

Kept inside app/ because a Databricks App deploys only this folder.
"""
import pandas as pd

DEFAULT_HORIZON = 7
# Columns of the downloadable forecast CSV: unchanged since the first release.
EXPORT_COLUMNS = ["commodity", "market", "date", "yhat", "lower", "upper"]
SCORE_COLUMNS = ["commodity", "market", "horizon", "model", "mape", "mae", "rmse", "test_mae",
                 "test_rmse", "test_mape", "eligible", "selected"]


def prepare_tables(fc, adv, scores=None, status=None):
    """Return (fc, adv, scores, status) with a `horizon` column everywhere.

    Older tables written before 14-day support have no `horizon`; they count as 7 days.
    Missing model scores become an empty table. Missing status is derived from the
    advisories: every pair that has an advisory is treated as having enough history.
    """
    fc, adv = fc.copy(), adv.copy()
    for d in (fc, adv):
        if "horizon" not in d.columns:
            d["horizon"] = DEFAULT_HORIZON
    # An old or differently shaped Delta table (no mae/rmse/...) counts as "no model scores".
    needed = {"commodity", "market", "model", "mae", "rmse", "mape"}
    if scores is None or scores.empty or not needed <= set(scores.columns):
        scores = pd.DataFrame(columns=SCORE_COLUMNS)
    elif "horizon" not in scores.columns:
        scores = scores.assign(horizon=DEFAULT_HORIZON)
    if status is None or status.empty:
        status = adv[["commodity", "market", "horizon"]].drop_duplicates().assign(
            ok=True, code="ok", message="")
    return fc, adv, scores, status


def available_horizons(adv: pd.DataFrame, status: pd.DataFrame) -> list:
    """Horizons present in the data (days), defaulting to [7]."""
    found = set(adv["horizon"].dropna().astype(int)) | set(status["horizon"].dropna().astype(int))
    return sorted(found) or [DEFAULT_HORIZON]


def for_pair(df: pd.DataFrame, crop: str, mandi: str, horizon: int) -> pd.DataFrame:
    """Rows of `df` for one crop, mandi and horizon."""
    return df[(df["commodity"] == crop) & (df["market"] == mandi) & (df["horizon"] == horizon)]


def export_frame(fc: pd.DataFrame) -> pd.DataFrame:
    """Forecast rows in the stable export schema (drops the internal `horizon` column)."""
    return fc[EXPORT_COLUMNS].reset_index(drop=True)


def export_csv(fc: pd.DataFrame) -> bytes:
    """UTF-8 CSV bytes of the export frame."""
    return export_frame(fc).to_csv(index=False).encode("utf-8")


def export_filename(crop: str, mandi: str, horizon: int) -> str:
    """Download name; the 7-day name is unchanged from the first release."""
    base = f"forecast_{crop}_{mandi}"
    if horizon != DEFAULT_HORIZON:
        base += f"_{horizon}d"
    return (base + ".csv").replace(" ", "_")


def _num(row, key, default):
    try:
        v = row[key]
    except (KeyError, TypeError):
        return default
    return default if pd.isna(v) else v


def insufficient_message(status_row, t: dict, horizon: int) -> str:
    """User-facing explanation in the language of `t` for a pair that cannot be forecast."""
    parts = [t["insufficient"]]
    if status_row is None:
        parts.append(t["no_forecast"])
        return " ".join(parts)
    code = str(_num(status_row, "code", ""))
    template = t.get(f"reason_{code}")
    if template:
        parts.append(template.format(
            n=int(_num(status_row, "n_points", 0)), need=int(_num(status_row, "required_points", 0)),
            h=horizon, share=float(_num(status_row, "observed_share", 0.0)),
            age=int(_num(status_row, "age_days", 0))))
    if bool(_num(status_row, "history_truncated", False)):
        parts.append(t["reason_truncated"])
    return " ".join(parts)


def comparison_table(scores: pd.DataFrame, t: dict) -> pd.DataFrame:
    """Model comparison for one pair/horizon, best validation MAE first, in language `t`."""
    s = scores.reindex(columns=list(scores.columns) + [c for c in SCORE_COLUMNS if c not in scores.columns])
    s["selected"] = s["selected"].fillna(False)
    s = s.sort_values("mae", na_position="last")
    out = pd.DataFrame({
        t["model"]: s["model"].map(lambda m: t["models"].get(m, m)),
        "MAE": s["mae"].round(1), "RMSE": s["rmse"].round(1), "MAPE %": s["mape"].round(2),
        t["test_mae"]: s["test_mae"].round(1), t["test_rmse"]: s["test_rmse"].round(1),
        t["chosen"]: s["selected"].map(lambda v: "✓" if bool(v) else ""),
    })
    return out.reset_index(drop=True)
