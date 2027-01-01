import json
import os

import streamlit as st

from kplib import profile as P
from kplib import ui
from kplib.ui import L

b = ui.bundle()
p = ui.profile()
ui.page_title("Farmer Profile", "शेतकरी प्रोफाइल", "👤")
st.caption(L("Optional. Set your crops and mandis once and the dashboard, calculators and assistant will use them. No account or phone number needed.",
             "ऐच्छिक. तुमची पिके व बाजार एकदा निवडा; डॅशबोर्ड, कॅल्क्युलेटर व सहाय्यक ते वापरतील. खाते किंवा फोन नंबर आवश्यक नाही."))

ui.chips(ui.chip(L("No account needed", "खाते आवश्यक नाही"), "good", "🔒"), ui.chip(L("No phone number asked", "फोन नंबर विचारला जात नाही"), "good", "📵"))
with st.form("profile_form"):
    c1, c2 = st.columns(2)
    name = c1.text_input(L("Name (optional)", "नाव (ऐच्छिक)"), p["name"], max_chars=60)
    village = c2.text_input(L("Village (optional)", "गाव (ऐच्छिक)"), p["village"], max_chars=60)
    d1, d2 = st.columns(2)
    district = d1.selectbox(L("District", "जिल्हा"), P.DISTRICTS, index=P.DISTRICTS.index(p["district"]) if p["district"] in P.DISTRICTS else 1)
    language = d2.radio(L("Preferred language", "पसंतीची भाषा"), P.LANGUAGES, index=P.LANGUAGES.index(p["language"]), horizontal=True)
    crops = st.multiselect(L("Crops of interest", "आवडीची पिके"), b.crops, default=[c for c in p["crops"] if c in b.crops], format_func=ui.crop_name)
    mandis = st.multiselect(L("Preferred mandis", "पसंतीचे बाजार"), b.markets, default=[m for m in p["mandis"] if m in b.markets], format_func=ui.mandi_name)
    qty = st.number_input(L("Default quantity (quintals)", "नेहमीचे प्रमाण (क्विंटल)"), min_value=0.5, max_value=float(P.MAX_QTY), value=float(p["default_quantity"]), step=1.0)
    saved = st.form_submit_button(L("Save profile", "प्रोफाइल जतन करा"), type="primary")

if saved:
    clean, errors = P.validate_profile({"name": name, "village": village, "district": district, "language": language, "crops": crops,
                                        "mandis": mandis, "default_quantity": qty}, b.crops, b.markets)
    if errors:
        st.error(L("Please check: ", "कृपया तपासा: ") + ", ".join(errors))
    else:
        st.session_state["kp_profile"] = clean
        st.session_state["kp_lang"] = clean["language"] if "kp_lang" not in st.session_state or st.session_state["kp_lang"] != clean["language"] else st.session_state["kp_lang"]
        d = os.getenv("KP_PROFILE_DIR")
        if d:
            try:
                P.ProfileStore(d).save(st.session_state.setdefault("kp_pid", P.ProfileStore.new_id()), clean)
            except Exception:
                st.warning(L("Could not save to disk; the profile is kept for this session only.", "डिस्कवर जतन करता आले नाही; प्रोफाइल फक्त या सत्रासाठी आहे."))
        st.success(L("Profile saved for this session.", "प्रोफाइल या सत्रासाठी जतन केले."))
        st.rerun()

ui.section_header("Keep your profile", "तुमचे प्रोफाइल सांभाळा", "💾")
st.caption(L("This app does not keep a user database. Download your profile to reuse it next time, or upload a saved one.",
             "या अ‍ॅपमध्ये वापरकर्ता डेटाबेस नाही. पुढच्या वेळी वापरण्यासाठी प्रोफाइल डाउनलोड करा किंवा जतन केलेले अपलोड करा."))
x1, x2 = st.columns(2)
x1.download_button(L("Download profile (JSON)", "प्रोफाइल डाउनलोड (JSON)"), json.dumps(p, ensure_ascii=False, indent=2).encode("utf-8"),
                   file_name="krishipulse_profile.json", mime="application/json")
up = x2.file_uploader(L("Upload profile", "प्रोफाइल अपलोड करा"), type="json", label_visibility="collapsed")
if up is not None and st.session_state.get("kp_imported") != up.name + str(up.size):
    imp, errs = P.import_profile(up.getvalue().decode("utf-8", "ignore")[:20000], b.crops, b.markets)
    if errs:
        st.error(L("That file is not a valid profile: ", "ही फाईल वैध प्रोफाइल नाही: ") + ", ".join(errs))
    else:
        st.session_state["kp_profile"] = imp
        st.session_state["kp_imported"] = up.name + str(up.size)
        st.rerun()
if st.button(L("Reset profile", "प्रोफाइल पुसा")):
    st.session_state["kp_profile"] = P.default_profile()
    st.rerun()
st.caption(L("Privacy: only the fields above are stored. Nothing is sent to other services.", "गोपनीयता: फक्त वरील माहिती साठवली जाते. काहीही इतर सेवांना पाठवले जात नाही."))
