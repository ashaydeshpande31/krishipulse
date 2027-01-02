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
from app_logic import (available_horizons, comparison_table, export_csv, export_filename, for_pair,
                       insufficient_message, prepare_tables)

HERE = Path(__file__).parent
DEMO_DIR = Path(os.getenv("KP_DEMO_DIR", HERE))  # override only for tests
CATALOG = os.getenv("KP_CATALOG", "workspace")
SCHEMA = os.getenv("KP_SCHEMA", "krishipulse")

TEXT = {
    "English": {"title": "KrishiPulse", "sub": "Mandi price forecasts for Amravati-region farmers",
                "crop": "Crop", "mandi": "Mandi", "latest": "Latest price", "pred": "Price in {h} days",
                "chg": "Expected change", "advice": "Suggestion", "compare": "Compare mandis",
                "disc": "Indicative estimate from historical prices. Not financial advice.",
                "WAIT": "Wait", "SELL_NOW": "Sell soon", "HOLD": "Hold steady",
                "price": "₹ / quintal", "conf": "Confidence",
                "download": "Download forecast (CSV)", "help_title": "How to read this",
                "help": ("- **Green line**: past prices at this mandi (last 90 days).\n"
                         "- **Dashed orange line**: expected price for the next {h} days; the shaded "
                         "band is the likely range.\n"
                         "- **Suggestion**: *Wait* = price expected to rise, *Sell soon* = expected "
                         "to fall, *Hold steady* = little change.\n"
                         "- **Confidence**: how closely past forecasts matched actual prices.\n"
                         "- **MAE / RMSE**: the typical size of the model's past mistakes in ₹ per "
                         "quintal. Smaller is better; RMSE punishes big misses more."),
                "horizon": "Forecast period", "days": "{h} days", "model": "Model",
                "mae": "Typical error (MAE)", "rmse": "Error (RMSE)",
                "basis_holdout": "Errors are measured on the most recent {h} days, which were "
                                 "kept aside and not used to choose the model.",
                "basis_validation": "Errors are measured on earlier test periods; there was not "
                                    "enough history to keep the latest days aside.",
                "band_note": "Shaded band: approximate range (about 80%) based on recent daily "
                             "price swings. It widens with time and is not a guarantee.",
                "conf_note": "Confidence is {conf}: the chosen model's past error was about "
                             "{mape:.1f}% of the price. Longer forecasts are less certain.",
                "chart_note": "Green line: past prices. Dashed orange line: forecast.",
                "conf_names": {"high": "High", "medium": "Medium", "low": "Low"},
                "compare_models": "How the models compare", "test_mae": "Held-out MAE",
                "test_rmse": "Held-out RMSE", "chosen": "Chosen",
                "model_note": "Lower error is better. The model with the lowest MAE on the "
                              "validation periods is used, so a simple model wins when a complex "
                              "one is not better. Held-out columns show the newest window that "
                              "was not used for choosing.",
                "models": {"naive": "Last price repeated", "seasonal_naive": "Last week repeated",
                           "moving_avg_7": "7-day average", "damped_trend": "Damped trend",
                           "seasonal_damped": "Damped trend + weekly pattern",
                           "ridge_lag": "Ridge regression on recent prices (ML)"},
                "insufficient": "Not enough historical data to generate a reliable forecast.",
                "no_forecast": "No forecast is available for this selection yet.",
                "reason_no_data": "No price observations were found.",
                "reason_too_short": "Found {n} usable days of prices; at least {need} are needed "
                                    "for a {h}-day forecast.",
                "reason_too_many_gaps": "Only {share:.0%} of days have an observed price "
                                        "(at least 60% are needed).",
                "reason_stale": "The latest price is {age} days old (at most 14 are allowed).",
                "reason_truncated": "History before a gap longer than 7 days was ignored.",
                "no_history": "No price history is available for this mandi."},
    "मराठी": {"title": "कृषीपल्स", "sub": "अमरावती विभागातील शेतकऱ्यांसाठी बाजारभाव अंदाज",
              "crop": "पीक", "mandi": "बाजार समिती", "latest": "सध्याचा भाव",
              "pred": "{h} दिवसांनंतरचा भाव",
              "chg": "अपेक्षित बदल", "advice": "सूचना", "compare": "बाजारांची तुलना",
              "disc": "हा अंदाज जुन्या भावांवर आधारित आहे, केवळ माहितीसाठी.",
              "WAIT": "थांबा", "SELL_NOW": "लवकर विक्री करा", "HOLD": "स्थिर राहा",
              "price": "₹ / क्विंटल", "conf": "विश्वासार्हता",
              "download": "अंदाज डाउनलोड करा (CSV)", "help_title": "हे कसे वाचावे",
              "help": ("- **हिरवी रेषा**: या बाजारातील मागील भाव (शेवटचे ९० दिवस).\n"
                       "- **तुटक नारिंगी रेषा**: पुढील {h} दिवसांचा अपेक्षित भाव; छायांकित पट्टा "
                       "म्हणजे संभाव्य श्रेणी.\n"
                       "- **सूचना**: *थांबा* = भाव वाढण्याची शक्यता, *लवकर विक्री करा* = भाव कमी "
                       "होण्याची शक्यता, *स्थिर राहा* = फारसा बदल नाही.\n"
                       "- **विश्वासार्हता**: मागील अंदाज प्रत्यक्ष भावाशी किती जुळले.\n"
                       "- **MAE / RMSE**: मॉडेलच्या मागील चुकांचा सरासरी आकार (₹ प्रति क्विंटल). "
                       "कमी असणे चांगले; RMSE मोठ्या चुकांना जास्त महत्त्व देते."),
              "horizon": "अंदाज कालावधी", "days": "{h} दिवस", "model": "मॉडेल",
              "mae": "सरासरी त्रुटी (MAE)", "rmse": "त्रुटी (RMSE)",
              "basis_holdout": "त्रुटी अलीकडील {h} दिवसांवर मोजली आहे; हे दिवस बाजूला ठेवले होते "
                               "आणि मॉडेल निवडण्यासाठी वापरले नाहीत.",
              "basis_validation": "त्रुटी आधीच्या चाचणी कालावधींवर मोजली आहे; अलीकडील दिवस बाजूला "
                                  "ठेवण्याइतका इतिहास नव्हता.",
              "band_note": "छायांकित पट्टा: अलीकडील रोजच्या भावातील चढ-उतारावर आधारित अंदाजे श्रेणी "
                           "(सुमारे ८०%). ती काळानुसार रुंद होते आणि त्याची हमी नाही.",
              "conf_note": "विश्वासार्हता {conf}: निवडलेल्या मॉडेलची मागील त्रुटी भावाच्या सुमारे "
                           "{mape:.1f}% होती. जास्त दिवसांचे अंदाज कमी निश्चित असतात.",
              "chart_note": "हिरवी रेषा: मागील भाव. तुटक नारिंगी रेषा: अंदाज.",
              "conf_names": {"high": "उच्च", "medium": "मध्यम", "low": "कमी"},
              "compare_models": "मॉडेल्सची तुलना", "test_mae": "बाजूला ठेवलेला MAE",
              "test_rmse": "बाजूला ठेवलेला RMSE", "chosen": "निवडलेले",
              "model_note": "त्रुटी कमी असणे चांगले. निवड कालावधींवर सर्वात कमी MAE असलेले मॉडेल "
                            "वापरले जाते, त्यामुळे गुंतागुंतीचे मॉडेल चांगले नसेल तर साधे मॉडेल निवडले "
                            "जाते. 'बाजूला ठेवलेले' स्तंभ निवडीसाठी न वापरलेला अलीकडील कालावधी दाखवतात.",
              "models": {"naive": "शेवटचा भाव कायम", "seasonal_naive": "मागील आठवड्याची पुनरावृत्ती",
                         "moving_avg_7": "७ दिवसांची सरासरी", "damped_trend": "मंद होणारा कल",
                         "seasonal_damped": "मंद होणारा कल + साप्ताहिक नमुना",
                         "ridge_lag": "अलीकडील भावांवर रिज रिग्रेशन (ML)"},
              "insufficient": "विश्वासार्ह अंदाज देण्यासाठी पुरेसा जुन्या भावांचा डेटा उपलब्ध नाही.",
              "no_forecast": "या निवडीसाठी अजून अंदाज उपलब्ध नाही.",
              "reason_no_data": "भावाची कोणतीही नोंद सापडली नाही.",
              "reason_too_short": "{h} दिवसांच्या अंदाजासाठी किमान {need} दिवसांचा भाव लागतो; "
                                  "फक्त {n} दिवस उपलब्ध आहेत.",
              "reason_too_many_gaps": "फक्त {share:.0%} दिवसांचा प्रत्यक्ष भाव नोंदलेला आहे "
                                      "(किमान ६०% हवा).",
              "reason_stale": "सर्वात नवीन भाव {age} दिवस जुना आहे (जास्तीत जास्त १४ दिवस चालतात).",
              "reason_truncated": "७ दिवसांपेक्षा मोठ्या खंडापूर्वीचा इतिहास वगळला आहे.",
              "no_history": "या बाजारासाठी भावाचा इतिहास उपलब्ध नाही."},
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


def _optional_sql(query: str):
    """Newer tables (model_scores, forecast_status) may not exist yet: treat as absent."""
    try:
        return _sql(query)
    except Exception:
        return None


def _optional_csv(name: str):
    path = DEMO_DIR / name
    return pd.read_csv(path) if path.exists() else None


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
            scores = _optional_sql(f"SELECT * FROM {t}.model_scores")
            status = _optional_sql(f"SELECT * FROM {t}.forecast_status")
            for d in (prices, fc):
                d["date"] = pd.to_datetime(d["date"])
            return prices, fc, adv, scores, status, "Databricks (live Delta tables)"
        except Exception as e:  # fall back to demo data but say so
            st.warning(f"Could not read Delta tables ({type(e).__name__}); showing demo data.")
    prices = pd.read_csv(DEMO_DIR / "demo_prices.csv", parse_dates=["date"])
    fc = pd.read_csv(DEMO_DIR / "demo_forecasts.csv", parse_dates=["date"])
    adv = pd.read_csv(DEMO_DIR / "demo_advisories.csv")
    return (prices, fc, adv, _optional_csv("demo_model_scores.csv"),
            _optional_csv("demo_status.csv"), "Demo data (bundled CSV, synthetic)")


def _show_chart(c):
    """Draw a chart inside the shared bordered box (plain chart when this page runs without kplib)."""
    try:
        from kplib import ui as _u
        _u.chart(c)
    except ImportError:
        st.altair_chart(c, width="stretch")


def _inr(value) -> str:
    return "–" if pd.isna(value) else f"₹{value:,.0f}"


def _history_chart(hist: pd.DataFrame, t: dict):
    return alt.Chart(hist).mark_line(color="#34d399").encode(
        x=alt.X("date:T", title=None),
        y=alt.Y("modal_price:Q", title=t["price"], scale=alt.Scale(zero=False)))


st.set_page_config(page_title="KrishiPulse", page_icon="🌾", layout="wide")
prices, forecasts, advisories, scores, status, source = load_data()
forecasts, advisories, scores, status = prepare_tables(forecasts, advisories, scores, status)

lang = (st.session_state["kp_lang"] if st.session_state.get("kp_lang") in TEXT
        else st.sidebar.radio("Language / भाषा", list(TEXT)))
t = TEXT[lang]
horizons = available_horizons(advisories, status)
try:  # forecast period goes in the shared top bar when this page runs inside the app shell
    from kplib import ui as _kui
    _slot = _kui.TOPBAR
except Exception:
    _slot = None
with (_slot if _slot is not None else st.sidebar):
    horizon = st.radio(t["horizon"], horizons, format_func=lambda h: t["days"].format(h=h), horizontal=True)
st.title(f"🌾 {t['title']}")
try:  # decorative crop strip; skipped when this page runs on its own without kplib
    from kplib import premium
    st.markdown(premium.scene("📈"), unsafe_allow_html=True)
except Exception:
    pass
st.caption(t["sub"])

pairs = status[status["horizon"] == horizon]
if pairs.empty:
    pairs = advisories[advisories["horizon"] == horizon]
c1, c2 = st.columns(2)
crop = c1.selectbox(t["crop"], sorted(pairs["commodity"].unique()))
mandis = sorted(pairs.loc[pairs["commodity"] == crop, "market"].unique())
mandi = c2.selectbox(t["mandi"], mandis)

adv_rows = for_pair(advisories, crop, mandi, horizon)
status_rows = for_pair(status, crop, mandi, horizon)
status_row = status_rows.iloc[0] if len(status_rows) else None
can_forecast = len(adv_rows) > 0 and (status_row is None or bool(status_row["ok"]))

hist = prices[(prices["commodity"] == crop) & (prices["market"] == mandi)].sort_values("date")
if not hist.empty:
    hist = hist[hist["date"] >= hist["date"].max() - pd.Timedelta(days=90)]

if not can_forecast:
    st.warning(insufficient_message(status_row, t, horizon))
    if hist.empty:
        st.info(t["no_history"])
    else:
        _show_chart(_history_chart(hist, t).properties(height=320))
        st.caption(t["chart_note"].split(".")[0] + ".")
    st.caption(f"{t['disc']}  ·  Data: {source}")
    st.stop()

row = adv_rows.iloc[0]
m1, m2, m3, m4 = st.columns(4)
m1.metric(t["latest"], f"₹{row['last_price']:,.0f}")
m2.metric(t["pred"].format(h=horizon), f"₹{row['predicted_price']:,.0f}", f"{row['change_pct']:+.1f}%")
m3.metric(t["advice"], t[row["action"]])
conf = str(row["confidence"]).lower()
m4.metric(t["conf"], t["conf_names"].get(conf, conf.title()))

e1, e2, e3 = st.columns(3)
e1.metric(t["model"], t["models"].get(row["model"], row["model"]))
e2.metric(t["mae"], _inr(row.get("mae")))
e3.metric(t["rmse"], _inr(row.get("rmse")))
basis = row.get("metric_basis")
if isinstance(basis, str) and f"basis_{basis}" in t:
    st.caption(t[f"basis_{basis}"].format(h=horizon))
if not pd.isna(row["mape"]):
    st.caption(t["conf_note"].format(conf=t["conf_names"].get(conf, conf.title()),
                                     mape=float(row["mape"])))

fc = for_pair(forecasts, crop, mandi, horizon)
base = _history_chart(hist, t)
band = alt.Chart(fc).mark_area(opacity=0.2, color="#f9a825").encode(x="date:T", y="lower:Q", y2="upper:Q")
line = alt.Chart(fc).mark_line(color="#f9a825", strokeDash=[5, 4]).encode(x="date:T", y="yhat:Q")
_show_chart((base + band + line).properties(height=320))
st.caption(f"{t['chart_note']} {t['band_note']}")

st.download_button(t["download"], export_csv(fc), file_name=export_filename(crop, mandi, horizon),
                   mime="text/csv")

summary = row["summary_mr"] if lang == "मराठी" else row["summary_en"]
st.info(summary)
with st.expander(t["help_title"]):
    st.markdown(t["help"].format(h=horizon))

pair_scores = for_pair(scores, crop, mandi, horizon)
if not pair_scores.empty:
    with st.expander(t["compare_models"]):
        st.dataframe(comparison_table((pair_scores[pair_scores["eligible"].astype(bool)] if "eligible" in pair_scores.columns else pair_scores), t),
                     hide_index=True, width="stretch")
        st.caption(t["model_note"])

from kplib import ui as kpui
kpui.section_header(t["compare"], t["compare"], "⚖️")
cmp = advisories[(advisories["commodity"] == crop) & (advisories["horizon"] == horizon)][
    ["market", "last_price", "predicted_price", "change_pct", "action"]].copy()
cmp["action"] = cmp["action"].map(lambda a: t[a])
cmp = cmp.sort_values("predicted_price", ascending=False).round(1)
cmp.columns = [t["mandi"], t["latest"], t["pred"].format(h=horizon), t["chg"] + " %", t["advice"]]
st.dataframe(cmp, hide_index=True, width="stretch", column_config={
    cmp.columns[1]: st.column_config.NumberColumn(format="localized", alignment="right"),
    cmp.columns[2]: st.column_config.NumberColumn(format="localized", alignment="right"),
    cmp.columns[3]: st.column_config.NumberColumn(format="%.1f", alignment="right")})

st.caption(f"{t['disc']}  ·  Data: {source}")
