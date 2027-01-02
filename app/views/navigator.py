import altair as alt
import pandas as pd
import streamlit as st

from kplib import finance, ui
from kplib.ui import L, inr

b = ui.bundle()
p = ui.profile()
ui.page_title("Mandi Profit Navigator", "बाजार नफा मार्गदर्शक", "🧭")
st.caption(L("Compare estimated net realization across mandis for your crop and quantity.",
             "तुमचे पीक व प्रमाण यासाठी वेगवेगळ्या बाजारांतील अंदाजे निव्वळ मिळकतीची तुलना करा."))
ui.data_banner(b)

c1, c2, c3 = st.columns([2, 1, 2])
crop = c1.selectbox(L("Crop", "पीक"), b.crops, index=ui.default_crop_index(b.crops), format_func=ui.crop_name, key=ui.k("nav_crop"))
qty = c2.number_input(L("Quantity (quintals)", "प्रमाण (क्विंटल)"), min_value=0.5, max_value=100000.0,
                      value=float(p.get("default_quantity", 10.0)), step=1.0, key=ui.k("nav_qty"))
village = c3.text_input(L("Your village / location (optional)", "तुमचे गाव / ठिकाण (ऐच्छिक)"), value=p.get("village", ""), max_chars=60)
st.caption(L("Distances are not calculated: KrishiPulse has no verified distance data. Enter your own transport cost for each mandi below.",
             "अंतर मोजले जात नाही, कारण पडताळलेली अंतराची माहिती उपलब्ध नाही. खाली प्रत्येक बाजारासाठी तुमचा वाहतूक खर्च भरा."))

quotes = finance.latest_quotes(b.prices, crop)
all_mandis = sorted(b.markets)
default_pref = [m for m in p.get("mandis", []) if m in all_mandis] or all_mandis
pref = st.multiselect(L("Mandis to compare", "तुलना करायचे बाजार"), all_mandis, default=default_pref, format_func=ui.mandi_name, key=ui.k("nav_pref"))
if not pref:
    ui.empty_state("Select at least one mandi.", "किमान एक बाजार निवडा.")
    st.stop()

st.markdown(ui.tag("input", "You enter", "तुम्ही भरा") + L("Expenses (leave blank if you don't know — it will be shown as unknown, not zero)",
            "खर्च (माहीत नसल्यास रिकामे ठेवा — ते शून्य नव्हे तर 'अज्ञात' दाखवले जाईल)"), unsafe_allow_html=True)
tr_df = pd.DataFrame({"mandi": pref, "transport": [None] * len(pref)})
tr_df["transport"] = tr_df["transport"].astype("float64")
edited = st.data_editor(tr_df, hide_index=True, width="stretch", key=ui.k(f"nav_tr_{crop}_{len(pref)}"),
                        column_config={"mandi": st.column_config.TextColumn(L("Mandi", "बाजार"), disabled=True),
                                       "transport": st.column_config.NumberColumn(L("Transport cost for the whole load (₹)", "संपूर्ण मालाचा वाहतूक खर्च (₹)"),
                                                                                   min_value=0.0, step=50.0)})
e1, e2 = st.columns(2)
other_pq = e1.number_input(L("Other charges per quintal (₹, e.g. hamali, commission)", "इतर शुल्क प्रति क्विंटल (₹, उदा. हमाली, कमिशन)"),
                           min_value=0.0, value=None, step=1.0, placeholder=L("unknown", "अज्ञात"), key=ui.k("nav_opq"))
other_flat = e2.number_input(L("Flat charges for the sale (₹)", "विक्रीसाठी एकरकमी शुल्क (₹)"),
                             min_value=0.0, value=None, step=10.0, placeholder=L("unknown", "अज्ञात"), key=ui.k("nav_oflat"))

transport = {r["mandi"]: (None if pd.isna(r["transport"]) else float(r["transport"])) for _, r in edited.iterrows()}
home = None
df = finance.compare_mandis(quotes, qty, transport, other_pq, other_flat, home_market=home, all_markets=pref)
best = finance.best_net(df)

if best["market"] is None:
    st.error(L("No usable price is available for the selected mandis.", "निवडलेल्या बाजारांसाठी वापरण्यायोग्य भाव उपलब्ध नाही."))
else:
    with st.container(border=True, key="kp-card-best"):
        st.markdown(ui.tag("est", "Estimate", "अंदाज") + L("Highest estimated net realization (on the costs you entered)",
                                                         "सर्वाधिक अंदाजे निव्वळ मिळकत (तुम्ही भरलेल्या खर्चानुसार)"), unsafe_allow_html=True)
        m1, m2 = st.columns(2)
        m1.metric(L("Best mandi", "सर्वोत्तम बाजार"), ui.mandi_name(best["market"]))
        m2.metric(L("Estimated net", "अंदाजे निव्वळ"), ui.inr(best["net_known"]))
        if best["reason"] == "some_expenses_unknown":
            st.warning(L("Some expenses are unknown, so this ranking only reflects the costs you entered. Mandis with a lower price but a higher unknown cost could rank differently.",
                         "काही खर्च अज्ञात आहेत, त्यामुळे ही क्रमवारी फक्त तुम्ही भरलेल्या खर्चावर आधारित आहे. अज्ञात खर्चामुळे क्रमवारी बदलू शकते."))

for r in df.itertuples():
    if r.status == "price_unavailable":
        st.warning(L(f"Price unavailable for {r.market}.", f"{ui.mandi_name(r.market)} साठी भाव उपलब्ध नाही."))
    elif r.status == "stale":
        st.warning(L(f"{r.market}: price is older than the other mandis ({pd.to_datetime(r.date).date()}); excluded from the best-mandi pick.",
                     f"{ui.mandi_name(r.market)}: भाव इतर बाजारांपेक्षा जुना आहे ({pd.to_datetime(r.date).date()}); सर्वोत्तम निवडीतून वगळला."))

ui.section_header("Mandi comparison", "बाजार तुलना", "⚖️")
cols = st.columns(min(3, max(1, len(df))))
for i, r in enumerate(df.sort_values("rank_net", na_position="last").itertuples()):
    with cols[i % len(cols)].container(border=True, key=f"kp-card-mandi-{i}"):
        badge = "🏆 " if (best["market"] == r.market) else ""
        st.markdown(f"**{badge}{ui.mandi_name(r.market)}**")
        st.metric(L("Modal price", "सर्वसाधारण भाव"), ui.inr(r.modal_price),
                  None if r.diff_vs_best_modal in (None,) or pd.isna(r.diff_vs_best_modal) else f"{r.diff_vs_best_modal:+,.0f} " + L("vs highest", "सर्वाधिकपेक्षा"))
        st.caption(f"{L('Min', 'किमान')} {ui.inr(r.min_price)} · {L('Max', 'कमाल')} {ui.inr(r.max_price)}")
        st.write(f"{L('Gross', 'एकूण मूल्य')}: {ui.inr(r.gross)}")
        st.write(f"{L('Net (known costs)', 'निव्वळ (ज्ञात खर्च)')}: **{ui.inr(r.net_known)}**")
        if not r.complete and r.gross is not None and not pd.isna(r.gross):
            st.caption("⚠ " + L("unknown: ", "अज्ञात: ") + ", ".join(r.unknown_costs))
        if r.date is not pd.NaT and pd.notna(r.date):
            st.caption(f"{L('Price date', 'भावाची तारीख')}: {pd.to_datetime(r.date).date()}")

plot = df[df["status"].isin(["ok", "stale"])].copy()
plot["mandi"] = plot["market"].map(ui.mandi_name)
if not plot.empty:
    g1, g2 = st.columns(2)
    with g1:
        st.markdown("**" + L("Price comparison (₹/quintal)", "भाव तुलना (₹/क्विंटल)") + "**")
        rng = alt.Chart(plot).mark_rule(color="#888", size=3).encode(x=alt.X("mandi:N", sort="-y", title=None), y=alt.Y("min_price:Q", scale=alt.Scale(zero=False), title="₹ / quintal"), y2="max_price:Q")
        pt = alt.Chart(plot).mark_point(color=ui.GREEN, size=110, filled=True).encode(x=alt.X("mandi:N", sort="-y"), y="modal_price:Q", tooltip=["mandi", "min_price", "modal_price", "max_price"])
        ui.chart((rng + pt).properties(height=260), L("Min to max price range and modal price for each mandi.", "प्रत्येक बाजारासाठी किमान ते कमाल भाव श्रेणी व सर्वसाधारण भाव."))
        st.caption(L("Grey line = min to max; green dot = modal price.", "राखाडी रेषा = किमान ते कमाल; हिरवा ठिपका = सर्वसाधारण भाव."))
    with g2:
        st.markdown("**" + L("Estimated net realization (₹)", "अंदाजे निव्वळ मिळकत (₹)") + "**")
        bar = alt.Chart(plot).mark_bar(color=ui.AMBER, cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(x=alt.X("mandi:N", sort="-y", title=None), y=alt.Y("net_known:Q", scale=alt.Scale(zero=False), title="₹ net"),
                                                                                                                tooltip=["mandi", "net_known"])
        ui.chart(bar.properties(height=260), L("Estimated net realization for each mandi.", "प्रत्येक बाजारासाठी अंदाजे निव्वळ मिळकत."))

ui.section_header("Expense breakdown", "खर्चाचे तपशील", "🧾")
bd = df[["market", "gross", "transport", "other", "net_known"]].copy()
bd["market"] = bd["market"].map(ui.mandi_name)
for c in ("gross", "transport", "other", "net_known"):
    bd[c] = bd[c].map(lambda v: ui.inr(v) if v is not None and not pd.isna(v) else L("unknown", "अज्ञात") if c in ("transport", "other") else "—")
bd.columns = [L("Mandi", "बाजार"), L("Gross value", "एकूण मूल्य"), L("Transport", "वाहतूक"), L("Other charges", "इतर शुल्क"), L("Net (known costs)", "निव्वळ (ज्ञात खर्च)")]
st.dataframe(bd, hide_index=True, width="stretch")
ui.csv_button(df.drop(columns=["unknown_costs"]).assign(date=lambda d: pd.to_datetime(d["date"]).dt.date), "Download comparison (CSV)", "तुलना डाउनलोड करा (CSV)", f"mandi_comparison_{crop}.csv", "dl_nav")

with st.expander(L("How is this calculated?", "हे कसे मोजले जाते?")):
    st.markdown(L(
        "- **Gross value** = quantity × modal price of that mandi (latest available price from the data source).\n"
        "- **Net realization** = gross value − transport cost − other charges.\n"
        "- Transport and other charges are **only what you enter**. If left blank they are *unknown* and shown as such; "
        "the net shown is then the net on known costs only.\n"
        "- Prices are mandi reports, not a guarantee of what you will receive. Quality, moisture, variety and bargaining can change the actual rate.\n"
        "- Distances are not used because no verified distance data is included.",
        "- **एकूण मूल्य** = प्रमाण × त्या बाजाराचा सर्वसाधारण भाव (डेटा स्रोतातील ताजा भाव).\n"
        "- **निव्वळ मिळकत** = एकूण मूल्य − वाहतूक खर्च − इतर शुल्क.\n"
        "- वाहतूक व इतर शुल्क **फक्त तुम्ही भरलेले** आहे. रिकामे ठेवल्यास ते *अज्ञात* दाखवले जाते व निव्वळ रक्कम फक्त ज्ञात खर्चानुसार असते.\n"
        "- भाव हे बाजार समितीचे अहवाल आहेत, प्रत्यक्ष मिळणाऱ्या दराची हमी नाही. प्रत, ओलावा, वाण व घासाघीस यानुसार दर बदलू शकतो.\n"
        "- पडताळलेली अंतराची माहिती नसल्याने अंतर वापरलेले नाही."))
