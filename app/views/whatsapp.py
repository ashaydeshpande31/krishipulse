"""WhatsApp Assistant admin page (KrishiPulse Anywhere).

Shows usage against the free allowance, the question queue, failed messages and recent conversations.
Two sources, always labelled:
  - the real message store, if this app can read one (set KP_WA_DB);
  - a SIMULATION with a mock Meta API, so the free-tier guardian can be seen without a WhatsApp account.
Phone numbers are never shown. Nothing here sends a real WhatsApp message.
"""
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

from kplib import ui
from kplib.ui import L

for _p in (Path(__file__).resolve().parents[1], Path(__file__).resolve().parents[2]):
    if (_p / "api").is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

ui.page_title("WhatsApp Assistant", "व्हॉट्सअ‍ॅप सहाय्यक", "📲")

try:
    from api.whatsapp import admin as adm
    from api.whatsapp.config import Settings
    from api.whatsapp.simulate import Simulation
    from api.whatsapp.store import Store
except ImportError:
    st.warning(L("The WhatsApp module is not included in this deployment, so this page cannot show anything. "
                 "Run `python scripts/sync_api_to_app.py`, commit, and redeploy the app.",
                 "या डिप्लॉयमेंटमध्ये व्हॉट्सअ‍ॅप मॉड्यूल नाही, त्यामुळे हे पान काही दाखवू शकत नाही."))
    st.stop()

st.caption(L("KrishiPulse Anywhere: farmers ask prices and forecasts on WhatsApp. This page protects the free "
             "messaging allowance: when it is used up, questions are saved in a queue and no extra message is sent.",
             "कृषीपल्स एनीव्हेअर: शेतकरी व्हॉट्सअ‍ॅपवर भाव व अंदाज विचारतात. हे पान मोफत मेसेज मर्यादेचे संरक्षण करते: "
             "मर्यादा संपल्यावर प्रश्न रांगेत जतन होतात आणि अतिरिक्त मेसेज पाठवला जात नाही."))
ui.chips(ui.chip(L("Phone numbers are never shown", "फोन नंबर कधीही दाखवले जात नाहीत"), "good", "🔒"),
         ui.chip(L("Nothing here sends a real WhatsApp message", "येथून प्रत्यक्ष व्हॉट्सअ‍ॅप मेसेज पाठवला जात नाही"), "info", "ℹ️"))
now = datetime.now(timezone.utc)
settings = Settings.from_env()
conn = adm.connection(settings)

c1, c2, c3 = st.columns(3)
c1.metric(L("Mode", "स्थिती"), L("Live", "प्रत्यक्ष") if conn["live"] else L("Dry run", "चाचणी (काहीही पाठवले जात नाही)"))
c2.metric(L("Meta credentials", "मेटा क्रेडेन्शियल्स"), L("set", "भरलेले") if conn["credentials_set"] else L("not set", "भरलेले नाहीत"))
c3.metric(L("Signature check", "सही तपासणी"), conn["signature_check"])
st.caption(L("This app does not host the public webhook. It runs as a separate service (api/main.py); this page "
             "reads the stored messages. See docs/WHATSAPP_SETUP.md.",
             "सार्वजनिक वेबहूक हे अ‍ॅप चालवत नाही. ती वेगळी सेवा आहे (api/main.py); हे पान साठवलेले संदेश वाचते."))

real_exists = Path(settings.db_path).exists()
LAB_REAL, LAB_SIM = L("Real message store", "प्रत्यक्ष संदेश साठा"), L("Simulation (mock Meta API)", "सिम्युलेशन (नकली मेटा API)")
choice = st.radio(L("Data shown", "दाखवलेली माहिती"), [LAB_REAL, LAB_SIM] if real_exists else [LAB_SIM],
                  horizontal=True, key=ui.k("wa_source"))
source = "real" if choice == LAB_REAL else "sim"

if source == "sim":
    st.info(L("SIMULATION: scripted farmers, a mock Meta API and a small allowance of 6 messages. "
              "No real WhatsApp message is sent. The prices come from the app's data (demo data is synthetic).",
              "सिम्युलेशन: ठरवलेले शेतकरी, नकली मेटा API आणि 6 मेसेजची छोटी मर्यादा. प्रत्यक्ष व्हॉट्सअ‍ॅप मेसेज पाठवला जात नाही."))
    st.caption(L("Want the real thing? A hosted app cannot hold a WhatsApp link, so the live assistant runs on your own "
                 "computer: download the repository and run `python scripts/run_whatsapp.py --app` (steps are in the README).",
                 "प्रत्यक्ष व्हॉट्सअ‍ॅप तुमच्या स्वतःच्या संगणकावर चालते: रिपॉझिटरी डाउनलोड करा आणि "
                 "`python scripts/run_whatsapp.py --app` चालवा (पायऱ्या README मध्ये)."))
    if not real_exists:
        st.caption(L("No real message store was found here, so only the simulation can be shown.",
                     "येथे प्रत्यक्ष संदेश साठा सापडला नाही, म्हणून फक्त सिम्युलेशन दाखवले आहे."))
    ca, cb, cc = st.columns(3)
    if ca.button(L("Run a simulated day", "एक सिम्युलेटेड दिवस चालवा"), key=ui.k("wa_run")):
        path = os.path.join(tempfile.mkdtemp(prefix="kp_wa_sim_"), "sim.db")
        sim = Simulation(path, bundle_loader=lambda: ui.bundle())
        st.session_state["wa_sim"] = sim
        st.session_state["wa_sim_log"] = sim.run_script()
    sim = st.session_state.get("wa_sim")
    if sim is not None and cb.button(L("Raise allowance to 20 and recover the queue", "मर्यादा 20 करा आणि रांग पूर्ण करा"),
                                     key=ui.k("wa_recover")):
        st.session_state["wa_recover"] = sim.recover(20)
    if sim is None:
        st.write(L("Press **Run a simulated day** to see the guardian work.", "**एक सिम्युलेटेड दिवस चालवा** दाबून पहा."))
        st.stop()
    if cc.button(L("Reset simulation", "सिम्युलेशन रीसेट करा"), key=ui.k("wa_reset")):
        for k in ("wa_sim", "wa_sim_log", "wa_recover"):
            st.session_state.pop(k, None)
        st.rerun()
    snap_settings, store = sim.settings, sim.store
    now = sim.now
    log = pd.DataFrame(st.session_state.get("wa_sim_log", []), columns=["farmer", "message", "result"])
    ui.section_header("What happened to each message", "प्रत्येक संदेशाचे काय झाले", "📨")
    st.dataframe(log, hide_index=True, width="stretch")
    if st.session_state.get("wa_recover"):
        st.success(L(f"Recovery result: {st.session_state['wa_recover']}", f"रांग पूर्ण करण्याचा निकाल: {st.session_state['wa_recover']}"))
    editable = False
else:
    snap_settings, store, editable = settings, Store(settings.db_path, settings.phone_salt), True

snap = adm.snapshot(snap_settings, store, now)
u = snap["usage"]

ui.section_header("Monthly usage", "मासिक वापर", "📊")
level_txt = {"ok": L("OK", "ठीक"), "warning": L("80% warning", "80% इशारा"),
             "high": L("90% high usage", "90% जास्त वापर"), "exhausted": L("Free allowance exhausted", "मोफत मर्यादा संपली")}
st.progress(min(u["usage_pct"] / 100, 1.0))
m1, m2, m3, m4 = st.columns(4)
m1.metric(L("Used", "वापरले"), f"{u['used']} / {u['allowance']}")
m2.metric(L("Remaining free", "उरलेले मोफत"), u["remaining"])
m3.metric(L("Usage", "वापर"), f"{u['usage_pct']}%")
m4.metric(L("Status", "स्थिती"), level_txt[u["level"]])
n1, n2, n3, n4 = st.columns(4)
n1.metric(L("Incoming", "आलेले"), u["incoming"])
n2.metric(L("Delivered", "पोहोचलेले"), u["delivered"])
n3.metric(L("Failed", "अयशस्वी"), u["failed"])
n4.metric(L("Estimated billable", "अंदाजे बिलयोग्य"), u["billable_estimate"])
st.caption(L(f"Billing period starts {u['period']}. Usage is counted from stored messages Meta accepted. "
             f"Paid messaging: {'ON' if u['paid_messaging'] else 'OFF (safe default)'}. "
             f"Cost: {'not configured' if u['estimated_cost'] is None else u['estimated_cost']}. "
             "The allowance is a limit you set; check Meta's current pricing before relying on it.",
             f"बिलिंग कालावधी {u['period']} पासून. वापर मेटाने स्वीकारलेल्या साठवलेल्या संदेशांवरून मोजला जातो. "
             "मर्यादा ही तुम्ही ठरवलेली आहे; मेटाचे सध्याचे दर तपासा."))
if u["level"] == "exhausted" and not u["paid_messaging"]:
    st.warning(L("Free allowance is used up and paid messaging is off. New questions are saved as "
                 "QUEUED_DUE_TO_LIMIT and nothing is sent.",
                 "मोफत मर्यादा संपली आहे आणि सशुल्क मेसेजिंग बंद आहे. नवीन प्रश्न QUEUED_DUE_TO_LIMIT म्हणून जतन होतात, काही पाठवले जात नाही."))

t1, t2, t3, t4 = st.tabs([L("Queue", "रांग"), L("Failed", "अयशस्वी"), L("Conversations", "संभाषणे"), L("Settings", "सेटिंग्ज")])
with t1:
    q = pd.DataFrame(snap["queued"])
    st.metric(L("Queued questions", "रांगेतील प्रश्न"), len(q))
    if q.empty:
        st.write(L("The queue is empty.", "रांग रिकामी आहे."))
    else:
        st.dataframe(q.drop(columns=["wamid"]), hide_index=True, width="stretch")
        st.caption(L("A new billing period does not make old questions free to answer: outside WhatsApp's 24-hour "
                     "window a reply needs an approved paid template, so they stay queued.",
                     "नवीन बिलिंग कालावधीमुळे जुन्या प्रश्नांना मोफत उत्तर देता येत नाही: 24 तासांच्या बाहेर मंजूर सशुल्क टेम्पलेट लागते, म्हणून ते रांगेत राहतात."))
        if editable:
            pick = st.selectbox(L("Cancel a question", "प्रश्न रद्द करा"), [""] + list(q["wamid"]), key=ui.k("wa_cancel"))
            if pick and st.button(L("Cancel selected", "निवडलेला रद्द करा"), key=ui.k("wa_cancel_btn")):
                adm.cancel_queued(store, pick)
                st.rerun()
with t2:
    f = pd.DataFrame(snap["failed"])
    st.metric(L("Failed messages", "अयशस्वी संदेश"), len(f))
    if f.empty:
        st.write(L("No failed messages.", "अयशस्वी संदेश नाहीत."))
    else:
        st.dataframe(f, hide_index=True, width="stretch")
        if editable:
            pick = st.selectbox(L("Retry (re-queue) a failed message", "अयशस्वी संदेश पुन्हा रांगेत टाका"), [0] + list(f["id"]), key=ui.k("wa_retry"))
            if pick and st.button(L("Re-queue", "पुन्हा रांगेत"), key=ui.k("wa_retry_btn")):
                adm.retry_failed(store, int(pick))
                st.rerun()
with t3:
    fm = snap["farmers"]
    a1, a2, a3, a4 = st.columns(4)
    a1.metric(L("Farmers", "शेतकरी"), fm["total"])
    a2.metric(L("Active", "सक्रिय"), fm["active"])
    a3.metric(L("Opted out", "बाहेर पडलेले"), fm["opted_out"])
    a4.metric(L("Alerts set", "सूचना"), snap["alerts"])
    st.dataframe(pd.DataFrame(snap["conversations"]), hide_index=True, width="stretch")
    st.caption(L("Farmers are shown by a short anonymous id; phone numbers are never displayed.",
                 "शेतकरी लहान अनामिक आयडीने दाखवले आहेत; फोन नंबर कधीही दाखवले जात नाहीत."))
    st.download_button(L("Export message log (no message text)", "संदेश नोंद निर्यात करा (मजकूर नाही)"),
                       adm.export_logs_csv(store).encode("utf-8-sig"), file_name="whatsapp_log.csv",
                       mime="text/csv", key=ui.k("wa_export"))
with t4:
    pol = snap["policy"]
    st.write(L("Safe defaults: paid messaging OFF, automatic queue ON, limit notice OFF.",
               "सुरक्षित डिफॉल्ट: सशुल्क मेसेजिंग बंद, स्वयंचलित रांग चालू, मर्यादा सूचना बंद."))
    st.json({k: v for k, v in pol.items()})
    if editable:
        with st.form(ui.k("wa_policy")):
            allowance = st.number_input(L("Monthly allowance (messages)", "मासिक मर्यादा (संदेश)"), 0, 1_000_000, int(pol["allowance"]))
            allow_paid = st.checkbox(L("Allow paid messaging", "सशुल्क मेसेजिंगला परवानगी"), bool(pol["allow_paid"]))
            auto_queue = st.checkbox(L("Process the queue automatically", "रांग आपोआप पूर्ण करा"), bool(pol["auto_queue"]))
            notice = st.checkbox(L("Send one short limit notice per farmer", "प्रत्येक शेतकऱ्याला एक छोटी मर्यादा सूचना पाठवा"), bool(pol["limit_notice"]))
            if st.form_submit_button(L("Save", "जतन करा")):
                adm.set_policy(store, allowance=allowance, allow_paid=allow_paid, auto_queue=auto_queue, limit_notice=notice)
                st.rerun()
    else:
        st.caption(L("Settings are read-only in the simulation.", "सिम्युलेशनमध्ये सेटिंग्ज फक्त वाचता येतात."))
