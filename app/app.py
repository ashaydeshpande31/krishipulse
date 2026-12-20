"""KrishiPulse - Databricks App (Streamlit).

Reads Delta tables through a SQL warehouse when running on Databricks and
falls back to bundled demo CSVs when run locally.
"""
import os
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

HERE = Path(__file__).parent
CATALOG = os.getenv("KP_CATALOG", "workspace")
SCHEMA = os.getenv("KP_SCHEMA", "krishipulse")

TEXT = {
    "English": {"title": "KrishiPulse", "sub": "Mandi price forecasts for Amravati-region farmers",
                "crop": "Crop", "mandi": "Mandi", "latest": "Latest price", "pred": "Price in 7 days",
                "chg": "Expected change", "advice": "Suggestion", "compare": "Compare mandis",
                "disc": "Indicative estimate from historical prices. Not financial advice.",
                "WAIT": "Wait", "SELL_NOW": "Sell soon", "HOLD": "Hold steady",
                "price": "₹ / quintal", "conf": "Confidence"},
    "मराठी": {"title": "कृषीपल्स", "sub": "अमरावती विभागातील शेतकऱ्यांसाठी बाजारभाव अंदाज",
              "crop": "पीक", "mandi": "बाजार समिती", "latest": "सध्याचा भाव", "pred": "७ दिवसांनंतरचा भाव",
              "chg": "अपेक्षित बदल", "advice": "सूचना", "compare": "बाजारांची तुलना",
              "disc": "हा अंदाज जुन्या भावांवर आधारित आहे, केवळ माहितीसाठी.",
              "WAIT": "थांबा", "SELL_NOW": "लवकर विक्री करा", "HOLD": "स्थिर राहा",
              "price": "₹ / क्विंटल", "conf": "विश्वासार्हता"},
}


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


@st.cache_data(ttl=600, show_spinner="Loading data...")
def load_data():
    if os.getenv("DATABRICKS_WAREHOUSE_ID"):
        try:
            t = f"{CATALOG}.{SCHEMA}"
            prices = _sql(f"SELECT commodity, market, date, AVG(modal_price) AS modal_price "
                          f"FROM {t}.prices_clean WHERE date >= date_sub(current_date(), 400) "
                          f"GROUP BY commodity, market, date")
            fc = _sql(f"SELECT * FROM {t}.forecasts")
            adv = _sql(f"SELECT * FROM {t}.advisories")
            for d in (prices, fc):
                d["date"] = pd.to_datetime(d["date"])
            return prices, fc, adv, "Databricks (live Delta tables)"
        except Exception as e:  # fall back to demo data but say so
            st.warning(f"Could not read Delta tables ({type(e).__name__}); showing demo data.")
    prices = pd.read_csv(HERE / "demo_prices.csv", parse_dates=["date"])
    fc = pd.read_csv(HERE / "demo_forecasts.csv", parse_dates=["date"])
    adv = pd.read_csv(HERE / "demo_advisories.csv")
    return prices, fc, adv, "Demo data (bundled CSV)"


st.set_page_config(page_title="KrishiPulse", page_icon="🌾", layout="wide")
prices, forecasts, advisories, source = load_data()

lang = st.sidebar.radio("Language / भाषा", list(TEXT))
t = TEXT[lang]
st.title(f"🌾 {t['title']}")
st.caption(t["sub"])

c1, c2 = st.columns(2)
crop = c1.selectbox(t["crop"], sorted(advisories["commodity"].unique()))
mandis = sorted(advisories.loc[advisories["commodity"] == crop, "market"].unique())
mandi = c2.selectbox(t["mandi"], mandis)

row = advisories[(advisories["commodity"] == crop) & (advisories["market"] == mandi)].iloc[0]
m1, m2, m3, m4 = st.columns(4)
m1.metric(t["latest"], f"₹{row['last_price']:,.0f}")
m2.metric(t["pred"], f"₹{row['predicted_price']:,.0f}", f"{row['change_pct']:+.1f}%")
m3.metric(t["advice"], t[row["action"]])
m4.metric(t["conf"], str(row["confidence"]).title())

hist = prices[(prices["commodity"] == crop) & (prices["market"] == mandi)].sort_values("date")
hist = hist[hist["date"] >= hist["date"].max() - pd.Timedelta(days=90)]
fc = forecasts[(forecasts["commodity"] == crop) & (forecasts["market"] == mandi)]

base = alt.Chart(hist).mark_line(color="#2e7d32").encode(
    x=alt.X("date:T", title=None), y=alt.Y("modal_price:Q", title=t["price"], scale=alt.Scale(zero=False)))
band = alt.Chart(fc).mark_area(opacity=0.2, color="#f9a825").encode(x="date:T", y="lower:Q", y2="upper:Q")
line = alt.Chart(fc).mark_line(color="#f9a825", strokeDash=[5, 4]).encode(x="date:T", y="yhat:Q")
st.altair_chart((base + band + line).properties(height=320), width="stretch")

summary = row["summary_mr"] if lang == "मराठी" else row["summary_en"]
st.info(summary)

st.subheader(t["compare"])
cmp = advisories[advisories["commodity"] == crop][
    ["market", "last_price", "predicted_price", "change_pct", "action"]].copy()
cmp["action"] = cmp["action"].map(lambda a: t[a])
cmp = cmp.sort_values("predicted_price", ascending=False).round(1)
cmp.columns = [t["mandi"], t["latest"], t["pred"], t["chg"] + " %", t["advice"]]
st.dataframe(cmp, hide_index=True, width="stretch")

st.caption(f"{t['disc']}  ·  Data: {source}")
