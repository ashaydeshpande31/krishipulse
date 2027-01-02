"""KrishiPulse - Databricks App entry point (Streamlit multipage shell).

The existing forecast page (app.py) is kept as-is and shown as "Price Forecast".
"""
import streamlit as st

from kplib import ui

st.set_page_config(page_title="KrishiPulse", page_icon="🌾", layout="wide")
ui.inject_css()
# Language switch first (CSS puts the sidebar content above the page list), then the brand line.
lang = st.sidebar.radio("Language / भाषा", ui.LANGS, key="kp_lang", horizontal=True)
st.sidebar.markdown('<div class="kp-brand"><span class="kp-logo" aria-hidden="true">🌾</span><span>KrishiPulse</span></div>'
                    f'<div class="kp-brand-sub">{ui.L("Mandi prices and decisions for farmers", "शेतकऱ्यांसाठी बाजारभाव व निर्णय")}</div>',
                    unsafe_allow_html=True)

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
ui.tour_sidebar_hint()
nav.run()
ui.footer()
