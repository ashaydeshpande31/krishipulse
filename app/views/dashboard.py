import altair as alt
import pandas as pd
import streamlit as st

from kplib import alerts as AL
from kplib import finance, ui, weather
from kplib.arrivals import has_arrivals, weekly_arrivals
from kplib.ui import L, inr

b = ui.bundle()
p = ui.profile()
ui.page_title("KrishiPulse", "कृषीपल्स", "🌾")
st.caption(L("Market and decision intelligence for farmers in the Amravati region.", "अमरावती विभागातील शेतकऱ्यांसाठी बाजार व निर्णय माहिती."))
ui.data_banner(b)

crops = [c for c in p.get("crops", []) if c in b.crops] or b.crops[:2]
mandis = [m for m in p.get("mandis", []) if m in b.markets] or b.markets[:2]
if not p.get("crops"):
    st.info(L("Showing default crops and mandis. Set yours in **Farmer Profile**.", "डिफॉल्ट पिके व बाजार दाखवत आहे. तुमचे **शेतकरी प्रोफाइल** मध्ये ठरवा."))

st.subheader(L("Current prices", "सध्याचे भाव"))
hist = b.prices.copy()
rows = []
for c in crops:
    for m in mandis:
        s = hist[(hist["commodity"] == c) & (hist["market"] == m)].groupby("date")["modal_price"].mean().sort_index()
        if s.empty:
            continue
        wk = (s.iloc[-1] - s.iloc[-8]) / s.iloc[-8] * 100 if len(s) > 7 else None
        adv = b.advisories[(b.advisories["commodity"] == c) & (b.advisories["market"] == m)]
        rows.append({"crop": c, "mandi": m, "price": float(s.iloc[-1]), "date": s.index[-1].date(), "wk": wk,
                     "fc": None if adv.empty else float(adv["change_pct"].iloc[0]),
                     "summary": None if adv.empty else adv["summary_mr" if ui.lang() == ui.MR else "summary_en"].iloc[0]})
if not rows:
    ui.empty_state("No price data for your selection.", "तुमच्या निवडीसाठी भावाची माहिती नाही.")
else:
    cols = st.columns(min(4, len(rows)))
    for i, r in enumerate(rows[:8]):
        with cols[i % len(cols)].container(border=True):
            st.caption(f"{ui.crop_name(r['crop'])} · {ui.mandi_name(r['mandi'])}")
            st.metric(L("Latest price", "ताजा भाव"), inr(r["price"]), None if r["wk"] is None else f"{r['wk']:+.1f}% " + L("in 7 days", "७ दिवसांत"))
            st.caption(f"{L('7-day estimate', '७ दिवसांचा अंदाज')}: {ui.pct(r['fc'])} · {r['date']}")

    st.subheader(L("Recent price movement", "अलीकडील भाव बदल"))
    h = hist[hist["commodity"].isin(crops) & hist["market"].isin(mandis)]
    h = h[h["date"] >= h["date"].max() - pd.Timedelta(days=60)].copy()
    h["series"] = h["commodity"].map(ui.crop_name) + " · " + h["market"].map(ui.mandi_name)
    st.altair_chart(alt.Chart(h).mark_line().encode(x=alt.X("date:T", title=None), y=alt.Y("modal_price:Q", title="₹ / " + L("quintal", "क्विंटल"), scale=alt.Scale(zero=False)),
                                                    color=alt.Color("series:N", title=None)).properties(height=280), width="stretch")

    st.subheader(L("Forecast summary", "अंदाज सारांश"))
    for r in rows[:4]:
        if r["summary"]:
            st.write(f"**{ui.crop_name(r['crop'])} · {ui.mandi_name(r['mandi'])}**: {r['summary']}")

st.subheader(L("Preferred mandi comparison", "पसंतीच्या बाजारांची तुलना"))
c0 = crops[0]
q = finance.latest_quotes(hist, c0)
q = q[q["market"].isin(mandis)] if len(mandis) else q
if q.empty:
    ui.empty_state("No comparison available.", "तुलना उपलब्ध नाही.")
else:
    q = q.assign(mandi=q["market"].map(ui.mandi_name))
    st.altair_chart(alt.Chart(q).mark_bar(color="#2e7d32").encode(x=alt.X("mandi:N", sort="-y", title=None), y=alt.Y("modal_price:Q", scale=alt.Scale(zero=False), title="₹"),
                                                                  tooltip=["mandi", "modal_price"]).properties(height=240, title=ui.crop_name(c0)), width="stretch")

w1, w2, w3 = st.columns(3)
with w1.container(border=True):
    st.markdown("**" + L("Weather", "हवामान") + "**")
    loc = mandis[0] if mandis[0] in weather.LOCATIONS else "Amravati"
    res = ui.weather_client().forecast(*weather.LOCATIONS[loc])
    if res.data:
        c = res.data["current"]
        st.metric(ui.mandi_name(loc), "—" if c["temperature_c"] is None else f"{c['temperature_c']:.0f} °C")
        st.caption(L("live" if res.status == "ok" else "last reading (stale)", "थेट" if res.status == "ok" else "शेवटची नोंद (जुनी)"))
    else:
        st.write(L("Live weather unavailable.", "थेट हवामान उपलब्ध नाही."))
with w2.container(border=True):
    st.markdown("**" + L("Arrivals", "आवक") + "**")
    if has_arrivals(b.arrivals):
        wk = weekly_arrivals(b.arrivals, c0, mandis[0])
        st.metric(L("This week (qtl)", "या आठवड्यात (क्विं.)"), f"{wk.iloc[-1]:,.0f}" if len(wk) else "—")
    else:
        st.write(L("Not available in this data source.", "या डेटा स्रोतात उपलब्ध नाही."))
with w3.container(border=True):
    st.markdown("**" + L("Alerts", "सूचना") + "**")
    rules = [AL.Rule(**r) for r in st.session_state.get("kp_rules", [])]
    act = AL.evaluate_rules(rules, hist, b.arrivals)
    st.metric(L("Triggered", "लागू"), len(act), help=L(f"{len(rules)} rules set", f"{len(rules)} नियम"))
    st.caption(L("Manage on the Alerts page.", "सूचना पानावर बदला."))
