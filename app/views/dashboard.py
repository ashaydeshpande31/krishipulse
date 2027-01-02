import html

import altair as alt
import pandas as pd
import streamlit as st

from kplib import alerts as AL
from kplib import finance, ui, weather
from kplib.arrivals import has_arrivals, weekly_arrivals
from kplib.ui import L, inr

b = ui.bundle()
p = ui.profile()

crops = [c for c in p.get("crops", []) if c in b.crops] or b.crops[:2]
mandis = [m for m in p.get("mandis", []) if m in b.markets] or b.markets[:2]

# ---- Hero: KPIs come from data the app already loads (nothing invented) ----
hist = b.prices.copy()
best_mandi, best_price, best_fc, best_action = None, None, None, None
quotes0 = finance.latest_quotes(hist, crops[0])
quotes0 = quotes0[quotes0["market"].isin(mandis)]
if not quotes0.empty:
    top = finance.best_net(finance.compare_mandis(quotes0, 1, all_markets=list(mandis)))  # price only: no costs entered
    if top["market"] is not None:
        best_mandi, best_price = top["market"], top["net_known"]
        adv0 = b.advisories[(b.advisories["commodity"] == crops[0]) & (b.advisories["market"] == best_mandi)]
        if "horizon" in adv0.columns:
            adv0 = adv0[adv0["horizon"] == 7]
        if not adv0.empty:
            best_fc, best_action = float(adv0["change_pct"].iloc[0]), str(adv0["action"].iloc[0])
pair = f"{ui.crop_name(crops[0])} · {ui.mandi_name(best_mandi)}" if best_mandi else "—"
ui.hero(L("KrishiPulse", "कृषीपल्स"),
        L("Know where to sell and when: mandi prices, forecasts and net-money comparison in your language.",
          "कुठे आणि केव्हा विकायचे ते जाणून घ्या: बाजारभाव, अंदाज आणि निव्वळ मिळकत तुलना, तुमच्या भाषेत."),
        [(L("Mandis tracked", "बाजार समित्या"), str(len(b.markets)), L("in the data source", "डेटा स्रोतात")),
         (L("Crops tracked", "पिके"), str(len(b.crops)), L("in the data source", "डेटा स्रोतात")),
         (L("Best price today (₹/quintal)", "आजचा सर्वोत्तम भाव (₹/क्विंटल)"), "—" if best_price is None else inr(best_price), pair),
         (L("7-day estimate there", "तिथला ७ दिवसांचा अंदाज"), ui.pct(best_fc), L("not a guarantee", "हमी नाही"))],
        chips_html=ui.chip(L("Synthetic demo data", "कृत्रिम डेमो डेटा"), "warn", "⚠️") if b.synthetic else "",
        icon="🌾")

ACTION = {"WAIT": (L("Wait", "थांबा"), "info", L("Price is expected to rise, so waiting may pay.", "भाव वाढण्याची शक्यता आहे, त्यामुळे थांबणे फायदेशीर ठरू शकते.")),
          "SELL_NOW": (L("Sell soon", "लवकर विक्री करा"), "warn", L("Price is expected to fall, so selling soon may be better.", "भाव कमी होण्याची शक्यता आहे, त्यामुळे लवकर विक्री करणे चांगले ठरू शकते.")),
          "HOLD": (L("Hold steady", "स्थिर राहा"), "neutral", L("Little change is expected.", "फारसा बदल अपेक्षित नाही."))}
a1, a2 = st.columns([2, 1])
with a1:
    if best_mandi is None:
        ui.card(L("Today's best action", "आजची सर्वोत्तम कृती"), L("No price data for your selection yet.", "तुमच्या निवडीसाठी अजून भावाची माहिती नाही."), icon="⭐")
    else:
        lab, kind, sentence = ACTION.get(best_action, (str(best_action), "neutral", ""))
        body = (f'<div class="kp-big">{html.escape(ui.crop_name(crops[0]))} → {html.escape(ui.mandi_name(best_mandi))} · {inr(best_price)}</div>'
                + L("Highest price among your mandis today, before transport and other costs.", "तुमच्या बाजारांमध्ये आज सर्वाधिक भाव, वाहतूक व इतर खर्चाआधी.")
                + (f"<br>{ui.chip(lab, kind)} {L('7-day estimate', '७ दिवसांचा अंदाज')}: {ui.pct(best_fc)}. {sentence}" if best_action else ""))
        foot = L("Indicative estimate from historical prices, not financial advice.", "हा अंदाज जुन्या भावांवर आधारित, केवळ माहितीसाठी; आर्थिक सल्ला नाही.")
        if b.synthetic:
            foot += " " + L("Demo data is synthetic.", "डेमो डेटा कृत्रिम आहे.")
        ui.card(L("Today's best action", "आजची सर्वोत्तम कृती"), body, icon="⭐", tone="good", raw=True, foot=foot)
        ui.page_link("views/navigator.py", L("Compare with your own costs", "तुमच्या खर्चासह तुलना करा"), "🧭")
with a2.container(border=True, key="kp-card-demo"):
    st.markdown("**🧭 " + L("New here?", "नवीन आहात?") + "**")
    st.caption(L("A short step-by-step tour of the main pages.", "मुख्य पानांची छोटी टप्प्याटप्प्याची ओळख."))
    ui.tour_start_button()
ui.guided_tour()

ui.page_title("KrishiPulse", "कृषीपल्स", "🌾")
st.caption(L("Market and decision intelligence for farmers in the Amravati region.", "अमरावती विभागातील शेतकऱ्यांसाठी बाजार व निर्णय माहिती."))
ui.data_banner(b)

if not p.get("crops"):
    st.info(L("Showing default crops and mandis. Set yours in **Farmer Profile**.", "डिफॉल्ट पिके व बाजार दाखवत आहे. तुमचे **शेतकरी प्रोफाइल** मध्ये ठरवा."))

ui.section_header("Current prices", "सध्याचे भाव", "💰")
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
        with cols[i % len(cols)].container(border=True, key=f"kp-card-price-{i}"):
            st.caption(f"{ui.crop_name(r['crop'])} · {ui.mandi_name(r['mandi'])}")
            st.metric(L("Latest price", "ताजा भाव"), inr(r["price"]), None if r["wk"] is None else f"{r['wk']:+.1f}% " + L("in 7 days", "७ दिवसांत"))
            st.caption(f"{L('7-day estimate', '७ दिवसांचा अंदाज')}: {ui.pct(r['fc'])} · {r['date']}")

    ui.section_header("Recent price movement", "अलीकडील भाव बदल", "📉")
    h = hist[hist["commodity"].isin(crops) & hist["market"].isin(mandis)]
    h = h[h["date"] >= h["date"].max() - pd.Timedelta(days=60)].copy()
    h["series"] = h["commodity"].map(ui.crop_name) + " · " + h["market"].map(ui.mandi_name)
    ui.chart(alt.Chart(h).mark_line(strokeWidth=2.5).encode(x=alt.X("date:T", title=None), y=alt.Y("modal_price:Q", title="₹ / " + L("quintal", "क्विंटल"), scale=alt.Scale(zero=False)),
                                                            color=alt.Color("series:N", title=None)).properties(height=320),
             L("Line chart of modal prices for your crops and mandis over the last 60 days.", "तुमच्या पिकांच्या व बाजारांच्या गेल्या ६० दिवसांच्या सर्वसाधारण भावाचा रेषा आलेख."))

    ui.section_header("Forecast summary", "अंदाज सारांश", "🔮")
    for r in rows[:4]:
        if r["summary"]:
            st.write(f"**{ui.crop_name(r['crop'])} · {ui.mandi_name(r['mandi'])}**: {r['summary']}")

ui.section_header("Preferred mandi comparison", "पसंतीच्या बाजारांची तुलना", "⚖️")
c0 = crops[0]
q = finance.latest_quotes(hist, c0)
q = q[q["market"].isin(mandis)] if len(mandis) else q
if q.empty:
    ui.empty_state("No comparison available.", "तुलना उपलब्ध नाही.")
else:
    q = q.assign(mandi=q["market"].map(ui.mandi_name))
    ui.chart(alt.Chart(q).mark_bar(color=ui.GREEN, cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(x=alt.X("mandi:N", sort="-y", title=None), y=alt.Y("modal_price:Q", scale=alt.Scale(zero=False), title="₹ / "+L("quintal","क्विंटल")),
                                                                                                           tooltip=["mandi", "modal_price"]).properties(height=280, title=ui.crop_name(c0)),
             L("Bar chart of the latest modal price in each preferred mandi.", "प्रत्येक पसंतीच्या बाजारातील ताज्या सर्वसाधारण भावाचा स्तंभ आलेख."))

w1, w2, w3 = st.columns(3)
with w1.container(border=True, key="kp-card-weather"):
    st.markdown("**" + L("Weather", "हवामान") + "**")
    loc = mandis[0] if mandis[0] in weather.LOCATIONS else "Amravati"
    with st.spinner(L("Checking the weather…", "हवामान तपासत आहे…")):
        res = ui.weather_client().forecast(*weather.LOCATIONS[loc])
    if res.data:
        c = res.data["current"]
        st.metric(ui.mandi_name(loc), "—" if c["temperature_c"] is None else f"{c['temperature_c']:.0f} °C")
        st.caption(L("live" if res.status == "ok" else "last reading (stale)", "थेट" if res.status == "ok" else "शेवटची नोंद (जुनी)"))
    else:
        st.write(L("Live weather unavailable.", "थेट हवामान उपलब्ध नाही."))
with w2.container(border=True, key="kp-card-arrivals"):
    st.markdown("**" + L("Arrivals", "आवक") + "**")
    if has_arrivals(b.arrivals):
        wk = weekly_arrivals(b.arrivals, c0, mandis[0])
        st.metric(L("This week (qtl)", "या आठवड्यात (क्विं.)"), f"{wk.iloc[-1]:,.0f}" if len(wk) else "—")
    else:
        st.write(L("Not available in this data source.", "या डेटा स्रोतात उपलब्ध नाही."))
with w3.container(border=True, key="kp-card-alerts"):
    st.markdown("**" + L("Alerts", "सूचना") + "**")
    rules = [AL.Rule(**r) for r in st.session_state.get("kp_rules", [])]
    act = AL.evaluate_rules(rules, hist, b.arrivals)
    st.metric(L("Triggered", "लागू"), len(act), help=L(f"{len(rules)} rules set", f"{len(rules)} नियम"))
    st.caption(L("Manage on the Alerts page.", "सूचना पानावर बदला."))

ui.section_header("Under the hood", "अंतर्गत रचना", "🛠️", "What powers KrishiPulse, as used in this project.", "कृषीपल्सला काय चालवते, या प्रकल्पात वापरल्याप्रमाणे.")
ui.under_the_hood(b)
