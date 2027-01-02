import altair as alt
import pandas as pd
import streamlit as st

from kplib import arrivals as A
from kplib import ui
from kplib.ui import L

b = ui.bundle()
ui.page_title("Arrival Analytics", "आवक विश्लेषण", "🚚")
st.caption(L("How much produce reaches each mandi, and how that moves with prices.", "प्रत्येक बाजारात किती माल येतो आणि तो भावांशी कसा बदलतो."))
ui.data_banner(b)

arr = b.arrivals if A.has_arrivals(b.arrivals) else None
if arr is None:
    st.warning(L("Arrival data is not available in the current data source. No arrival numbers are shown or estimated.",
                 "सध्याच्या डेटा स्रोतात आवकेची माहिती उपलब्ध नाही. आवकेचे कोणतेही आकडे दाखवले किंवा अंदाजे दिले जात नाहीत."))
    with st.expander(L("Analyse my own arrivals file", "माझी आवक फाईल तपासा")):
        st.caption(L("CSV columns: commodity, market, date, and arrivals_qtl (quintals) or arrivals_tonnes. The file is used only in this session.",
                     "CSV स्तंभ: commodity, market, date आणि arrivals_qtl (क्विंटल) किंवा arrivals_tonnes. फाईल फक्त या सत्रात वापरली जाते."))
        up = st.file_uploader(L("Upload CSV", "CSV अपलोड करा"), type="csv")
        if up is not None:
            try:
                raw = pd.read_csv(up, nrows=200000)
                st.session_state["kp_arrivals"] = A.normalize_arrivals(raw)
            except Exception as e:
                st.error(L(f"Could not read the file: {e}", f"फाईल वाचता आली नाही: {e}"))
    arr = st.session_state.get("kp_arrivals")
    if arr is None or arr.empty:
        st.stop()
    st.success(L(f"Using your uploaded file ({len(arr):,} rows).", f"तुमची अपलोड केलेली फाईल वापरत आहे ({len(arr):,} ओळी)."))

crops = sorted(arr["commodity"].unique())
c1, c2, c3 = st.columns(3)
crop = c1.selectbox(L("Crop", "पीक"), crops, format_func=ui.crop_name, key=ui.k("ar_crop"))
mk = sorted(arr.loc[arr["commodity"] == crop, "market"].unique())
market = c2.selectbox(L("Mandi", "बाजार"), mk, format_func=ui.mandi_name, key=ui.k("ar_m"))
dmin, dmax = arr["date"].min().date(), arr["date"].max().date()
start, end = c3.date_input(L("Date range", "तारीख श्रेणी"), (max(dmin, (arr["date"].max() - pd.Timedelta(days=180)).date()), dmax), min_value=dmin, max_value=dmax) \
    if dmin < dmax else (dmin, dmax)

daily = A.daily_arrivals(arr, crop, market, start, end)
if daily.empty:
    ui.empty_state("No arrivals for this selection.", "या निवडीसाठी आवक नाही.")
    st.stop()
m = st.columns(3)
m[0].metric(L("Total in range (quintals)", "श्रेणीतील एकूण (क्विंटल)"), f"{daily.sum():,.0f}")
wk = A.weekly_arrivals(arr, crop, market, start, end)
m[1].metric(L("Latest week", "ताजा आठवडा"), f"{wk.iloc[-1]:,.0f}", None if len(wk) < 2 or wk.iloc[-2] == 0 else f"{(wk.iloc[-1]-wk.iloc[-2])/wk.iloc[-2]*100:+.0f}%")
m[2].metric(L("Average per day", "दिवसाची सरासरी"), f"{daily.mean():,.0f}")

flag = A.detect_unusual(A.daily_arrivals(arr, crop, market))
ch = alt.Chart(daily.rename("qtl").reset_index()).mark_line(color=ui.BLUE, strokeWidth=2.2).encode(x=alt.X("date:T", title=None), y=alt.Y("qtl:Q", title=L("quintals/day", "क्विंटल/दिवस")))
if len(flag):
    f = flag[(flag["date"] >= pd.Timestamp(start)) & (flag["date"] <= pd.Timestamp(end))]
    ch = ch + alt.Chart(f).mark_point(color="#e53935", size=80, filled=True).encode(x="date:T", y="value:Q", tooltip=["date", "value", "baseline"])
ui.section_header("Daily arrivals", "दैनिक आवक", "🚚")
ui.chart(ch.properties(height=280), L("Line chart of daily arrivals in quintals; red dots mark unusual days.", "दैनिक आवकेचा (क्विंटल) रेषा आलेख; लाल ठिपके असामान्य दिवस दर्शवतात."))
st.caption(L("Red dots = unusual days compared with the previous 28 days (robust statistical test; needs at least 56 days of data).",
             "लाल ठिपके = मागील २८ दिवसांच्या तुलनेत असामान्य दिवस (सांख्यिकी चाचणी; किमान ५६ दिवसांचा डेटा हवा)."))

ui.section_header("Weekly arrivals vs weekly average price", "साप्ताहिक आवक व साप्ताहिक सरासरी भाव", "📊")
pw = b.prices[(b.prices["commodity"] == crop) & (b.prices["market"] == market)].groupby("date")["modal_price"].mean().resample("W").mean().rename("price")
j = pd.concat([A.weekly_arrivals(arr, crop, market).rename("arrivals"), pw], axis=1).dropna().reset_index()
if len(j):
    base = alt.Chart(j).encode(x=alt.X("date:T", title=None))
    ui.chart(alt.layer(base.mark_bar(color=ui.BLUE, opacity=.6).encode(y=alt.Y("arrivals:Q", title=L("arrivals (qtl)", "आवक (क्विं.)"))),
                       base.mark_line(color=ui.AMBER, strokeWidth=2.5).encode(y=alt.Y("price:Q", title="₹ / quintal", scale=alt.Scale(zero=False)))).resolve_scale(y="independent").properties(height=280),
             L("Weekly arrivals as bars and weekly average price as a line.", "साप्ताहिक आवक स्तंभांनी व साप्ताहिक सरासरी भाव रेषेने दर्शवला आहे."))
r = A.price_vs_arrival(arr, b.prices, crop, market)
if r["status"] == "ok":
    st.metric("Spearman ρ", f"{r['rho']:+.2f}", help=f"n = {r['n']} weeks")
st.caption(r["note"])

g1, g2 = st.columns(2)
with g1:
    ui.section_header("Mandi-wise", "बाजारनिहाय", "🏪")
    st.dataframe(A.compare_by(arr, "market", crop, None, start, end).round(0), hide_index=True, width="stretch")
with g2:
    ui.section_header("Crop-wise (this mandi)", "पीकनिहाय (हा बाजार)", "🌱")
    st.dataframe(A.compare_by(arr, "commodity", None, market, start, end).round(0), hide_index=True, width="stretch")
if len(flag):
    ui.section_header("Unusual days", "असामान्य दिवस", "🔎")
    st.dataframe(flag.tail(15).round(1), hide_index=True, width="stretch")
