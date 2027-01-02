import altair as alt
import pandas as pd
import streamlit as st

from kplib import scenarios, ui
from kplib.scenarios import Expenses
from kplib.ui import L, inr

b = ui.bundle()
p = ui.profile()
ui.page_title("Sell Decision Simulator", "विक्री निर्णय सिम्युलेटर", "🧮")
st.caption(L("Compare selling scenarios using market data and a back-tested forecast. This is a what-if tool, not advice and not a guarantee.",
             "बाजार माहिती व तपासलेल्या अंदाजाच्या आधारे विक्रीचे पर्याय तपासा. हे 'काय झाले तर' साधन आहे, सल्ला किंवा हमी नाही."))
ui.data_banner(b)


@st.cache_data(ttl=600, show_spinner=L("Validating forecast…", "अंदाज तपासत आहे…"))
def _forecast(crop, mandi, token):
    s = ui.bundle().prices
    s = s[(s["commodity"] == crop) & (s["market"] == mandi)].groupby("date")["modal_price"].mean().sort_index()
    s = s.asfreq("D").ffill(limit=7).dropna()
    return s, scenarios.forecast_points(s, (7, 14))


c1, c2, c3 = st.columns(3)
crop = c1.selectbox(L("Crop", "पीक"), b.crops, index=ui.default_crop_index(b.crops), format_func=ui.crop_name, key=ui.k("sim_crop"))
mandis = sorted(b.advisories.loc[b.advisories["commodity"] == crop, "market"].unique())
mandi = c2.selectbox(L("Mandi", "बाजार"), mandis, index=ui.default_mandi_index(mandis), format_func=ui.mandi_name, key=ui.k("sim_mandi"))
qty = c3.number_input(L("Quantity (quintals)", "प्रमाण (क्विंटल)"), min_value=0.5, max_value=100000.0,
                      value=float(p.get("default_quantity", 10.0)), step=1.0, key=ui.k("sim_qty"))
c4, c5 = st.columns(2)
pct_today = c4.slider(L("Percentage to sell today", "आज विकायचे प्रमाण (%)"), 0, 100, 50, 5, key=ui.k("sim_pct"))
later_h = c5.radio(L("Sell the rest after", "उर्वरित विक्री"), [7, 14], horizontal=True, key=ui.k("sim_h"),
                   format_func=lambda h: L(f"{h} days", f"{h} दिवसांनी"))
st.markdown(ui.tag("input", "You enter", "तुम्ही भरा") + L("Selling expenses (blank = unknown, not zero)", "विक्री खर्च (रिकामे = अज्ञात, शून्य नव्हे)"), unsafe_allow_html=True)
e1, e2, e3 = st.columns(3)
tr_pq = e1.number_input(L("Transport ₹/quintal", "वाहतूक ₹/क्विंटल"), min_value=0.0, value=None, step=1.0, placeholder=L("unknown", "अज्ञात"), key=ui.k("sim_tr"))
ot_pq = e2.number_input(L("Other charges ₹/quintal", "इतर शुल्क ₹/क्विंटल"), min_value=0.0, value=None, step=1.0, placeholder=L("unknown", "अज्ञात"), key=ui.k("sim_ot"))
flat = e3.number_input(L("Flat charge per sale ₹", "प्रति विक्री एकरकमी शुल्क ₹"), min_value=0.0, value=None, step=10.0, placeholder=L("unknown", "अज्ञात"), key=ui.k("sim_flat"))

series, fc = _forecast(crop, mandi, b.loaded_at)
if series.empty:
    ui.empty_state("No price history for this selection.", "या निवडीसाठी भावाचा इतिहास नाही.")
    st.stop()
today_price = float(series.iloc[-1])
st.markdown(f"{ui.tag('data', 'From data source', 'डेटा स्रोतातून')} {L('Latest modal price', 'ताजा सर्वसाधारण भाव')}: **{inr(today_price)}** ({series.index[-1].date()})", unsafe_allow_html=True)

if fc["status"] == "insufficient_data" or not fc["points"]:
    st.warning(L(f"Only {fc['n_points']} days of history: not enough to forecast reliably (need 90+). Only the 'sell today' scenario is shown.",
                 f"फक्त {fc['n_points']} दिवसांचा इतिहास आहे: विश्वासार्ह अंदाजासाठी पुरेसा नाही (९०+ हवे). फक्त 'आज विक्री' दाखवली आहे."))
df = scenarios.build_scenarios(qty, today_price, fc, Expenses(tr_pq, ot_pq, flat), pct_today, later_h)

label = {"today": L("Sell 100% today", "१००% आज विका"), "h7": L("Sell 100% after 7 days", "१००% ७ दिवसांनी विका"),
         "h14": L("Sell 100% after 14 days", "१००% १४ दिवसांनी विका"),
         "split": L(f"Sell {pct_today}% today, rest after {later_h} days", f"{pct_today}% आज, उर्वरित {later_h} दिवसांनी")}
st.markdown(ui.tag("est", "Estimates", "अंदाज") + L("Scenario comparison (₹)", "पर्यायांची तुलना (₹)"), unsafe_allow_html=True)
rows = []
for r in df.itertuples():
    if r.status != "ok":
        rows.append([label[r.key], "—", "—", "—", "—", L("forecast unavailable", "अंदाज उपलब्ध नाही"), "—", "—"])
        continue
    has_rng = r.net_low is not None and not pd.isna(r.net_low) and r.key != "today"
    exp_txt = inr(r.expenses) if (r.complete or r.expenses > 0) else L("unknown", "अज्ञात")
    rows.append([label[r.key], inr(r.gross), exp_txt + ("" if r.complete or exp_txt == L("unknown", "अज्ञात") else " *"), inr(r.net_known),
                 f"{inr(r.net_low)} – {inr(r.net_high)}" if has_rng else (L("no range", "श्रेणी नाही") if r.key != "today" else "—"),
                 "—" if r.key == "today" else f"{r.diff_vs_today:+,.0f}",
                 f"{r.upside_vs_today:+,.0f}" if has_rng else "—", f"{r.downside_vs_today:+,.0f}" if has_rng else "—"])
tbl = pd.DataFrame(rows, columns=[L("Scenario", "पर्याय"), L("Gross", "एकूण"), L("Known expenses", "ज्ञात खर्च"),
                                  L("Net (known costs)", "निव्वळ (ज्ञात खर्च)"), L("Net range (80%)", "निव्वळ श्रेणी (८०%)"),
                                  L("Difference vs today", "आजच्या तुलनेत फरक"), L("Possible upside", "संभाव्य वाढ"), L("Possible downside", "संभाव्य घट")])
st.dataframe(tbl, hide_index=True, width="stretch")
if not df["complete"].dropna().all():
    st.caption("* " + L("Some expenses are unknown and not included.", "काही खर्च अज्ञात आहेत व समाविष्ट नाहीत."))

ok = df[df["status"] == "ok"].copy()
ok["scenario"] = ok["key"].map(label)
xs = alt.X("scenario:N", sort=list(ok["scenario"]), title=None, axis=alt.Axis(labelAngle=-20, labelLimit=160))
layers = alt.Chart(ok).mark_point(color=ui.AMBER, size=140, filled=True).encode(
    x=xs, y=alt.Y("net_known:Q", scale=alt.Scale(zero=False), title="₹ net"), tooltip=["scenario", "net_known"])
rng = ok.dropna(subset=["net_low"])
rng = rng[rng["key"] != "today"]
if len(rng):
    layers = alt.Chart(rng).mark_rule(color="#888", size=4).encode(x=xs, y=alt.Y("net_low:Q", scale=alt.Scale(zero=False)), y2="net_high:Q") + layers
ui.chart(layers.properties(height=300), L("Estimated net for each selling scenario, with a range where enough back-test samples exist.", "प्रत्येक विक्री पर्यायासाठी अंदाजे निव्वळ; पुरेसे चाचणी नमुने असल्यास श्रेणीसह."))
st.caption(L("Dots = estimated net on known costs. Grey line = 80% range from past forecast errors (shown only when enough back-test samples exist).",
             "ठिपका = ज्ञात खर्चानुसार अंदाजे निव्वळ. राखाडी रेषा = मागील अंदाज-चुकांवर आधारित ८०% श्रेणी (पुरेसे नमुने असतानाच दाखवली जाते)."))

pts = fc.get("points", {})
if pts:
    ui.section_header("Forecast model and validation", "अंदाज मॉडेल व पडताळणी", "🧪")
    mt = pd.DataFrame([{L("Horizon (days)", "कालावधी (दिवस)"): h, L("Model", "मॉडेल"): v["model"], "MAE ₹": round(v["mae"], 1), "RMSE ₹": round(v["rmse"], 1),
                        "MAPE %": round(v["mape"], 2), L("Beats naive baseline", "साध्या मॉडेलपेक्षा चांगले"): {True: "✔", False: "✘", None: "—"}[v["beats_naive"]],
                        L("Back-test origins", "चाचणी संख्या"): v["n_origins"],
                        L("Forecast price", "अंदाजित भाव"): inr(v["yhat"])} for h, v in pts.items()])
    st.dataframe(mt, hide_index=True, width="stretch")
    for h, v in pts.items():
        if not v["band"]["supported"]:
            st.caption(L(f"{h}-day range not shown: {v['band']['reason']}.", f"{h} दिवसांची श्रेणी दाखवली नाही: पुरेसे चाचणी नमुने नाहीत."))

with st.expander(L("About the uncertainty", "अनिश्चिततेबद्दल")):
    st.markdown(L(
        "- The forecast is picked by a rolling back-test: the model is trained only on past data and scored on later data.\n"
        "- The 80% range comes from how far past forecasts of the same model and horizon missed the actual price. It means roughly 8 in 10 past forecasts landed inside such a range — **not** that the next price will.\n"
        "- If there are too few back-test samples, no range is shown.\n"
        "- Forecasts do not know about weather shocks, policy changes or sudden demand changes. Forecast prices are never actual market prices.",
        "- अंदाज 'रोलिंग बॅक-टेस्ट' ने निवडला आहे: मॉडेल फक्त जुन्या माहितीवर शिकवले जाते व नंतरच्या माहितीवर तपासले जाते.\n"
        "- ८०% श्रेणी म्हणजे त्याच मॉडेलचे मागील अंदाज प्रत्यक्ष भावापासून किती चुकले यावर आधारित. म्हणजे साधारण १० पैकी ८ मागील अंदाज अशा श्रेणीत होते — पुढचा भाव त्यात येईलच अशी **हमी नाही**.\n"
        "- चाचणी नमुने कमी असतील तर श्रेणी दाखवली जात नाही.\n"
        "- हवामानातील धक्के, धोरण बदल किंवा अचानक मागणी बदल अंदाजात नसतात. अंदाजित भाव म्हणजे प्रत्यक्ष बाजारभाव नव्हे."))
ui.csv_button(df.drop(columns=["unknown_costs"], errors="ignore"), "Download scenarios (CSV)", "पर्याय डाउनलोड करा (CSV)", f"scenarios_{crop}_{mandi}.csv", "dl_sim")
