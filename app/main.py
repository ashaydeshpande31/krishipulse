"""KrishiPulse - Databricks App entry point (Streamlit multipage shell).

The existing forecast page (app.py) is kept as-is and shown as "Price Forecast".
"""
import streamlit as st

from kplib import ui

st.set_page_config(page_title="KrishiPulse", page_icon="🌾", layout="wide")
ui.inject_css()
# Sidebar: logo block first, then the language switch in a bordered box, then the page list (CSS orders them).
st.sidebar.markdown(ui.brand_html(), unsafe_allow_html=True)
with st.sidebar.container(border=True, key="kp-langbox"):
    lang = st.radio("Language / भाषा", ui.LANGS, key="kp_lang", horizontal=True)

NAV = [("views/dashboard.py", "dashboard", "Dashboard", "डॅशबोर्ड", "🏠"),
       ("views/prices.py", "prices", "Mandi Prices", "बाजारभाव", "💹"),
       ("app.py", "forecast", "Price Forecast", "भाव अंदाज", "📈"),
       ("views/navigator.py", "navigator", "Mandi Profit Navigator", "बाजार नफा मार्गदर्शक", "🧭"),
       ("views/simulator.py", "simulator", "Sell Decision Simulator", "विक्री निर्णय सिम्युलेटर", "🧮"),
       ("views/weather.py", "weather", "Weather Intelligence", "हवामान माहिती", "🌦️"),
       ("views/arrivals.py", "arrivals", "Arrival Analytics", "आवक विश्लेषण", "🚚"),
       ("views/profile.py", "profile", "Farmer Profile", "शेतकरी प्रोफाइल", "👤"),
       ("views/assistant.py", "assistant", "AI Assistant", "एआय सहाय्यक", "💬"),
       ("views/alerts.py", "alerts", "Alerts", "सूचना", "🔔"),
       ("views/whatsapp.py", "whatsapp", "WhatsApp Assistant", "व्हॉट्सअ‍ॅप सहाय्यक", "📲")]
pages = [st.Page(path, title=(mr if lang == ui.MR else en), icon=icon, url_path=url, default=(url == "dashboard"))
         for path, url, en, mr, icon in NAV]
nav = st.navigation(pages)
# Page controls (forecast period) go in a slim top bar, only on the page that has them.
ui.TOPBAR = st.container(horizontal=True, vertical_alignment="center", key="kp-topbar") if nav.url_path == "forecast" else None
ui.tour_sidebar_hint()
nav.run()
ui.footer()
