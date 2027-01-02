import pandas as pd
import streamlit as st

from kplib import alerts as AL
from kplib import ui
from kplib.ui import L

b = ui.bundle()
p = ui.profile()
ui.page_title("Alerts", "सूचना", "🔔")
st.caption(L("Set rules and see which ones are triggered by the latest data. Alerts are shown here; automatic push messages need the scheduled job (see README).",
             "नियम ठरवा व ताज्या माहितीनुसार कोणते लागू झाले ते पहा. सूचना येथे दिसतात; स्वयंचलित संदेशांसाठी शेड्यूल्ड जॉब लागतो (README पहा)."))
ui.data_banner(b)

rules = st.session_state.setdefault("kp_rules", [])
with st.form("add_rule", clear_on_submit=True):
    c1, c2, c3, c4 = st.columns([2, 2, 2, 2])
    kind = c1.selectbox(L("Alert type", "सूचना प्रकार"), AL.KINDS, format_func=lambda k: {
        "above": L("Price rises to or above", "भाव या पातळीपर्यंत/वर गेला"), "below": L("Price falls to or below", "भाव या पातळीपर्यंत/खाली गेला"),
        "move": L("Moves by % in 7 days", "७ दिवसांत % बदल"), "arrival": L("Unusual arrivals", "असामान्य आवक")}[k])
    crop = c2.selectbox(L("Crop", "पीक"), b.crops, index=ui.default_crop_index(b.crops), format_func=ui.crop_name)
    mandi = c3.selectbox(L("Mandi", "बाजार"), b.markets, index=ui.default_mandi_index(b.markets), format_func=ui.mandi_name)
    thr = c4.number_input(L("Threshold (₹ or %)", "मर्यादा (₹ किंवा %)"), min_value=0.0, value=6000.0, step=50.0)
    if st.form_submit_button(L("Add rule", "नियम जोडा")):
        try:
            rule = AL.Rule(kind, crop, mandi, float(thr) if kind != "arrival" else 0.0)
            if rule not in [AL.Rule(**r) for r in rules]:
                rules.append(rule.__dict__.copy())
        except ValueError as e:
            st.error(str(e))
        st.rerun()

if rules:
    ui.section_header("Your rules", "तुमचे नियम", "📋")
    for i, r in enumerate(list(rules)):
        c1, c2 = st.columns([6, 1])
        c1.write(f"{r['kind']} · {ui.crop_name(r['crop'])} · {ui.mandi_name(r['market'])} · {r['threshold']:g}")
        if c2.button("✕", key=ui.k(f"del{i}")):
            rules.pop(i)
            st.rerun()

active = AL.evaluate_rules([AL.Rule(**r) for r in rules], b.prices, b.arrivals)
ui.section_header("Triggered now", "सध्या लागू", "🚨")
if not rules:
    ui.empty_state("No rules yet. Add one above.", "अजून नियम नाहीत. वर एक जोडा.")
elif not active:
    ui.empty_state("None of your rules are triggered by the latest data.", "ताज्या माहितीनुसार तुमचा कोणताही नियम लागू नाही.")
for a in active:
    st.warning(a.message_mr if ui.lang() == ui.MR else a.message_en)
if any(r["kind"] == "arrival" for r in rules) and not b.arrivals is not None:
    st.caption(L("Arrival alerts need arrival data, which this data source does not have.", "आवक सूचनांसाठी आवक माहिती हवी, जी या स्रोतात नाही."))

ui.section_header("Daily market summary", "दैनिक बाजार सारांश", "📰")
en, mr = AL.daily_summary(b.advisories, p.get("crops") or None, p.get("mandis") or None)
txt = mr if ui.lang() == ui.MR else en
with st.container(border=True, key="kp-summarybox"):
    st.text(txt)
st.download_button(L("Download summary (TXT)", "सारांश डाउनलोड (TXT)"), txt.encode("utf-8"), file_name="krishipulse_daily_summary.txt")
