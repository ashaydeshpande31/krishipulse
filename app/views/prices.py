import altair as alt
import pandas as pd
import streamlit as st

from kplib import finance, ui
from kplib.ui import L, inr

b = ui.bundle()
ui.page_title("Mandi Prices", "बाजारभाव", "💹")
ui.data_banner(b)

crop = st.selectbox(L("Crop", "पीक"), b.crops, index=ui.default_crop_index(b.crops), format_func=ui.crop_name)
q = finance.latest_quotes(b.prices, crop).sort_values("modal_price", ascending=False)
if q.empty:
    ui.empty_state("No price data for this crop.", "या पिकासाठी भावाची माहिती नाही.")
    st.stop()

qq = q.dropna(subset=["modal_price"])
if not qq.empty:
    hi, lo = qq.iloc[0], qq.iloc[-1]
    ui.kpi_row([(L("Highest modal price", "सर्वाधिक सर्वसाधारण भाव"), inr(hi["modal_price"]), ui.mandi_name(hi["market"])),
                (L("Lowest modal price", "सर्वात कमी सर्वसाधारण भाव"), inr(lo["modal_price"]), ui.mandi_name(lo["market"])),
                (L("Gap between mandis", "बाजारांमधील फरक"), inr(hi["modal_price"] - lo["modal_price"]), L("per quintal", "प्रति क्विंटल"))])
st.markdown(ui.tag("data", "From data source", "डेटा स्रोतातून") + L("Latest price per mandi (₹ per quintal)", "प्रत्येक बाजारातील ताजा भाव (₹ प्रति क्विंटल)"),
            unsafe_allow_html=True)
show = q.rename(columns={"market": L("Mandi", "बाजार"), "date": L("Price date", "भावाची तारीख"),
                         "min_price": L("Min", "किमान"), "modal_price": L("Modal", "सर्वसाधारण"), "max_price": L("Max", "कमाल")})
show[L("Mandi", "बाजार")] = show[L("Mandi", "बाजार")].map(ui.mandi_name)
show[L("Price date", "भावाची तारीख")] = pd.to_datetime(show[L("Price date", "भावाची तारीख")]).dt.date
NUM = st.column_config.NumberColumn(format="localized", alignment="right")
st.dataframe(show, hide_index=True, width="stretch",
             column_config={L("Min", "किमान"): NUM, L("Modal", "सर्वसाधारण"): NUM, L("Max", "कमाल"): NUM})
ui.csv_button(show, "Download prices (CSV)", "भाव डाउनलोड करा (CSV)", f"prices_{crop}.csv", "dl_prices")

c1, c2 = st.columns(2)
with c1:
    ui.section_header("Modal price by mandi", "बाजारानुसार सर्वसाधारण भाव", "📊")
    bar = alt.Chart(q.assign(mandi=q["market"].map(ui.mandi_name))).mark_bar(color=ui.GREEN, cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(
        x=alt.X("mandi:N", sort="-y", title=None, axis=alt.Axis(labelAngle=-30)),
        y=alt.Y("modal_price:Q", title="₹ / " + L("quintal", "क्विंटल"), scale=alt.Scale(zero=False)),
        tooltip=["mandi", "modal_price"])
    ui.chart(bar.properties(height=280), L("Bar chart of the latest modal price in each mandi.", "प्रत्येक बाजारातील ताज्या सर्वसाधारण भावाचा स्तंभ आलेख."))
with c2:
    ui.section_header("Last 90 days", "गेले ९० दिवस", "📈")
    h = b.prices[b.prices["commodity"] == crop]
    h = h[h["date"] >= h["date"].max() - pd.Timedelta(days=90)].assign(mandi=lambda d: d["market"].map(ui.mandi_name))
    line = alt.Chart(h).mark_line(strokeWidth=2.2).encode(x=alt.X("date:T", title=None),
                                                          y=alt.Y("modal_price:Q", title="₹ / " + L("quintal", "क्विंटल"), scale=alt.Scale(zero=False)),
                                                          color=alt.Color("mandi:N", title=None))
    ui.chart(line.properties(height=280), L("Line chart of modal price in each mandi over the last 90 days.", "प्रत्येक बाजारातील गेल्या ९० दिवसांच्या सर्वसाधारण भावाचा रेषा आलेख."))
