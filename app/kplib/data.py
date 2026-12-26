"""Data access for the multi-page app: Databricks SQL warehouse when available, else demo CSVs."""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .log import log_event

APP_DIR = Path(__file__).resolve().parent.parent
CATALOG = os.getenv("KP_CATALOG", "workspace")
SCHEMA = os.getenv("KP_SCHEMA", "krishipulse")


@dataclass
class Bundle:
    prices: pd.DataFrame          # commodity, market, date, modal_price, [min_price, max_price]
    forecasts: pd.DataFrame
    advisories: pd.DataFrame
    arrivals: pd.DataFrame | None  # None when the source has no arrival data
    source: str                   # "databricks" | "demo"
    source_label: str
    loaded_at: str
    synthetic: bool
    notes: list = field(default_factory=list)

    @property
    def crops(self):
        return sorted(self.advisories["commodity"].unique())

    @property
    def markets(self):
        return sorted(self.advisories["market"].unique())


def _sql(query: str) -> pd.DataFrame:
    from databricks import sql
    from databricks.sdk.core import Config

    cfg = Config()
    host = re.sub(r"^https?://", "", cfg.host)
    with sql.connect(server_hostname=host,
                     http_path=f"/sql/1.0/warehouses/{os.environ['DATABRICKS_WAREHOUSE_ID']}",
                     credentials_provider=lambda: cfg.authenticate) as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            return cur.fetchall_arrow().to_pandas()


def _synthetic_flag() -> bool:
    """Data is treated as synthetic unless KP_DATA_IS_SYNTHETIC=0 (set it when real data is loaded)."""
    return os.getenv("KP_DATA_IS_SYNTHETIC", "1") != "0"


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())


def load_bundle() -> Bundle:
    notes = []
    if os.getenv("DATABRICKS_WAREHOUSE_ID"):
        try:
            t = f"{CATALOG}.{SCHEMA}"
            prices = _sql(f"SELECT commodity, market, date, AVG(min_price) AS min_price, AVG(max_price) AS max_price, "
                          f"AVG(modal_price) AS modal_price FROM {t}.prices_clean "
                          f"WHERE date >= date_sub(current_date(), 800) GROUP BY commodity, market, date")
            fc = _sql(f"SELECT * FROM {t}.forecasts")
            adv = _sql(f"SELECT * FROM {t}.advisories")
            for d in (prices, fc):
                d["date"] = pd.to_datetime(d["date"])
            arrivals = None
            try:  # optional Gold table (notebook 04); absent unless the source has arrival data
                arrivals = _sql(f"SELECT commodity, market, date, arrivals_qtl FROM {t}.arrivals_daily")
                arrivals["date"] = pd.to_datetime(arrivals["date"])
            except Exception:
                notes.append("No arrivals_daily table found: arrival analytics unavailable.")
            return Bundle(prices, fc, adv, arrivals, "databricks", "Databricks (Delta tables)", _now(),
                          _synthetic_flag(), notes)
        except Exception as e:
            log_event("delta read failed, using demo data", level=30, error=type(e).__name__)
            notes.append(f"Could not read Delta tables ({type(e).__name__}); showing demo data.")
    prices = pd.read_csv(APP_DIR / "demo_history.csv", parse_dates=["date"])
    fc = pd.read_csv(APP_DIR / "demo_forecasts.csv", parse_dates=["date"])
    adv = pd.read_csv(APP_DIR / "demo_advisories.csv")
    return Bundle(prices, fc, adv, None, "demo", "Demo data (bundled CSV)", _now(), True,
                  notes + ["Bundled demo data is synthetic sample data."])
