import streamlit as st

from kplib import ui
from kplib.assistant import Assistant
from kplib.ui import L

b = ui.bundle()
p = ui.profile()
ui.page_title("AI Assistant", "एआय सहाय्यक", "💬")
ui.ai_orb()
st.caption(L("Ask about prices, the best mandi, weekly change, the 7-day forecast or arrivals. Answers come only from KrishiPulse data; if data is missing, the assistant says so.",
             "भाव, सर्वोत्तम बाजार, आठवड्याचा बदल, ७ दिवसांचा अंदाज किंवा आवक याबद्दल विचारा. उत्तरे फक्त कृषीपल्स डेटावरून येतात; माहिती नसल्यास सहाय्यक तसे सांगतो."))
st.caption(L("Text only. Voice input/output is not implemented.", "फक्त मजकूर. आवाज सुविधा अजून नाही."))
ui.chips(ui.chip(L("Answers only from KrishiPulse data", "उत्तरे फक्त कृषीपल्स डेटावरून"), "good", "✅"),
         ui.chip(L("Says so when data is missing", "माहिती नसल्यास तसे सांगतो"), "info", "ℹ️"))
ui.data_banner(b)

bot = Assistant(b)
hist = st.session_state.setdefault("kp_chat", [])
sugg = [L("What is today's cotton price in Achalpur?", "अचलपूरमध्ये आज कापसाचा भाव किती?"),
        L("Which mandi has the best price for soybean?", "सोयाबीनसाठी कोणत्या बाजारात सर्वाधिक भाव आहे?"),
        L("How has cotton price changed this week in Akola?", "या आठवड्यात अकोल्यात कापसाचा भाव कसा बदलला?"),
        L("What does the 7-day cotton forecast for Amravati say?", "अमरावतीसाठी कापसाचा ७ दिवसांचा अंदाज काय सांगतो?"),
        L("How have cotton arrivals changed in Akola?", "अकोल्यात कापसाची आवक कशी बदलली?")]
st.write(L("Suggested questions", "सुचवलेले प्रश्न"))
cols = st.columns(2)
picked = None
for i, s in enumerate(sugg):
    if cols[i % 2].button(s, key=ui.k(f"sg{i}"), width="stretch"):
        picked = s

for m in hist:
    with st.chat_message(m["role"]):
        st.write(m["text"])
        if m.get("sources"):
            st.caption(" · ".join(m["sources"]))
q = st.chat_input(L("Ask a question…", "प्रश्न विचारा…")) or picked
if q:
    with st.spinner(L("Looking up the data…", "माहिती शोधत आहे…")):
        a = bot.answer(q, ui.lang(), p)
    hist.append({"role": "user", "text": q})
    hist.append({"role": "assistant", "text": a.text, "sources": a.sources})
    del hist[:-40]
    st.rerun()
if hist and st.button(L("Clear conversation", "संभाषण पुसा")):
    st.session_state["kp_chat"] = []
    st.rerun()
