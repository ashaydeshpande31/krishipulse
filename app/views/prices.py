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

st.markdown(ui.tag("data", "From data source", "डेटा स्रोतातून") + L("Latest price per mandi (₹ per quintal)", "प्रत्येक बाजारातील ताजा भाव (₹ प्रति क्विंटल)"),
            unsafe_allow_html=True)
show = q.rename(columns={"market": L("Mandi", "बाजार"), "date": L("Price date", "भावाची तारीख"),
                         "min_price": L("Min", "किमान"), "modal_price": L("Modal", "सर्वसाधारण"), "max_price": L("Max", "कमाल")})
show[L("Mandi", "बाजार")] = show[L("Mandi", "बाजार")].map(ui.mandi_name)
show[L("Price date", "भावाची तारीख")] = pd.to_datetime(show[L("Price date", "भावाची तारीख")]).dt.date
st.dataframe(show, hide_index=True, width="stretch")
ui.csv_button(show, "Download prices (CSV)", "भाव डाउनलोड करा (CSV)", f"prices_{crop}.csv", "dl_prices")

c1, c2 = st.columns(2)
with c1:
    st.subheader(L("Modal price by mandi", "बाजारानुसार सर्वसाधारण भाव"))
    bar = alt.Chart(q.assign(mandi=q["market"].map(ui.mandi_name))).mark_bar(color="#2e7d32").encode(
        x=alt.X("mandi:N", sort="-y", title=None, axis=alt.Axis(labelAngle=-30)),
        y=alt.Y("modal_price:Q", title="₹ / " + L("quintal", "क्विंटल"), scale=alt.Scale(zero=False)),
        tooltip=["mandi", "modal_price"])
    st.altair_chart(bar.properties(height=280), width="stretch")
with c2:
    st.subheader(L("Last 90 days", "गेले ९० दिवस"))
    h = b.prices[b.prices["commodity"] == crop]
    h = h[h["date"] >= h["date"].max() - pd.Timedelta(days=90)].assign(mandi=lambda d: d["market"].map(ui.mandi_name))
    line = alt.Chart(h).mark_line().encode(x=alt.X("date:T", title=None),
                                           y=alt.Y("modal_price:Q", title="₹ / " + L("quintal", "क्विंटल"), scale=alt.Scale(zero=False)),
                                           color=alt.Color("mandi:N", title=None))
    st.altair_chart(line.properties(height=280), width="stretch")
