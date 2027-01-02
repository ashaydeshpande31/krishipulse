"""Shared Streamlit helpers: language, formatting, cached data, banners and the KrishiPulse design system."""
from __future__ import annotations

import html
import math
import os

import pandas as pd
import streamlit as st

from . import data as _data
from . import premium
from . import profile as prof
from .data import Bundle, load_bundle
from .weather import WeatherClient

LANGS = ["English", "मराठी"]
TOPBAR = None  # set by main.py each run: the top-bar container that pages can add controls to
MR = "मराठी"

# Chart palette shared by every page (readable on dark and light backgrounds).
GREEN, AMBER, BLUE = "#34d399", "#f5c451", "#5aa9ff"
PALETTE = [GREEN, AMBER, BLUE, "#ff8a72", "#b39ddb", "#4dd0c4"]

CSS = """
<style>
@property --kpd {syntax: '<integer>'; initial-value: 0; inherits: false;}
@keyframes kp-count {from {--kpd: 0;}}
@keyframes kp-rise {from {opacity: 0; transform: translateY(10px);} to {opacity: 1; transform: none;}}
:root {
  --kp-green: #1e7e46; --kp-deep: #0b3d2e; --kp-amber: #f9a825; --kp-blue: #4f8fd6;
  --kp-line: rgba(128,128,128,.30); --kp-card: rgba(128,128,128,.08); --kp-radius: 16px;
  --kp-shadow: 0 1px 2px rgba(0,0,0,.10), 0 8px 22px rgba(0,0,0,.10); --kp-focus: #3b82f6;
}
html, body, .stApp, .stMarkdown, [data-testid="stSidebar"], button, input, textarea {
  font-family: "Inter", "Segoe UI", "Noto Sans", "Noto Sans Devanagari", "Nirmala UI", system-ui,
               -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif;
}
.block-container, [data-testid="stMainBlockContainer"] {padding-top: 3.5rem !important; padding-bottom: 3rem; max-width: 1200px;}
h1 {font-weight: 800; letter-spacing: -0.02em;}
h1, h2, h3 {letter-spacing: -0.01em;}
[data-testid="stMetricValue"] {font-size: 1.55rem; font-weight: 700;}
/* legacy tags (ui.tag) */
.kp-tag {display:inline-block; padding:1px 8px; border-radius:10px; font-size:.72rem; font-weight:600; margin-right:6px;}
.kp-data {background:#1b3a2a; color:#9be3b4;}
.kp-input {background:#1d2f4a; color:#a9c8f5;}
.kp-est {background:#4a3a14; color:#f3d58a;}
.kp-warn {background:#4a1d1d; color:#f5b0b0;}

/* chips: solid colours so contrast holds in dark and light themes */
.kp-chip {display:inline-flex; align-items:center; gap:.3rem; padding:.18rem .65rem; border-radius:999px; font-size:.8rem;
  font-weight:600; line-height:1.4; margin:0 .4rem .3rem 0; background:#e6e8eb; color:#1f262d;}
.kp-chip-good {background:#d4f0de; color:#0b4d27;} .kp-chip-warn {background:#ffe7ad; color:#5c3d00;}
.kp-chip-bad {background:#ffd9d6; color:#7a1510;} .kp-chip-info {background:#d6e7fb; color:#0f3868;}

/* cards */
.kp-card {background: var(--kp-card); border: 1px solid var(--kp-line); border-radius: var(--kp-radius); padding: 1rem 1.2rem;
  margin: .3rem 0 1rem; box-shadow: var(--kp-shadow); transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;}
.kp-card:hover, [class*="st-key-kp-card"]:hover {transform: translateY(-2px); border-color: var(--kp-green);
  box-shadow: 0 2px 4px rgba(0,0,0,.12), 0 12px 28px rgba(0,0,0,.16);}
[class*="st-key-kp-card"] {border-radius: var(--kp-radius) !important; box-shadow: var(--kp-shadow);
  transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;}
.kp-card-title {display:flex; align-items:center; gap:.5rem; font-weight:700; font-size:1.05rem; margin-bottom:.35rem;}
.kp-card-body {font-size:.97rem; line-height:1.55;}
.kp-card-foot {margin-top:.55rem; font-size:.84rem; opacity:.8;}
.kp-good {border-left: 6px solid #2fa866;} .kp-warnc {border-left: 6px solid #f9a825;}
.kp-badc {border-left: 6px solid #e5735f;} .kp-infoc {border-left: 6px solid #4f8fd6;}
.kp-big {font-size: 1.5rem; font-weight: 800; line-height: 1.25; margin: .1rem 0 .3rem;}

/* section headers */
.kp-sec {display:flex; align-items:center; gap:.55rem; margin: 1.7rem 0 .7rem; padding-bottom: .4rem; font-size: 1.35rem;
  font-weight: 700; border-bottom: 2px solid rgba(47,168,102,.40);}
.kp-sec-sub {margin: -.3rem 0 .8rem; font-size: .92rem; opacity: .8;}

/* hero */
.kp-hero {background: linear-gradient(135deg, #0b3d2e 0%, #14532d 45%, #15803d 100%); color: #fff; border-radius: 22px;
  padding: 1.6rem 1.7rem 1.3rem; margin: 0 0 1.2rem; box-shadow: 0 12px 34px rgba(11,61,46,.35); position: relative; overflow: hidden;
  animation: kp-rise .6s ease both;}
.kp-hero::after {content: ""; position: absolute; right: -60px; top: -80px; width: 260px; height: 260px; border-radius: 50%;
  background: radial-gradient(circle, rgba(249,168,37,.55), rgba(249,168,37,0) 70%); pointer-events: none;}
.kp-hero-slim {padding: 1rem 1.1rem;} .kp-hero-slim .kp-kpis {margin-top: 0;}
.kp-hero-name {font-size: 2.1rem; font-weight: 800; letter-spacing: -0.02em; line-height: 1.15;}
.kp-hero-promise {font-size: 1.05rem; margin: .35rem 0 .7rem; max-width: 46rem; color: #f0fff4;}
.kp-kpis {display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: .8rem; margin-top: .6rem; position: relative; z-index: 1;}
.kp-kpi {background: rgba(255,255,255,.13); border: 1px solid rgba(255,255,255,.28); border-radius: 14px; padding: .8rem 1rem;
  transition: transform .18s ease, background .18s ease;}
.kp-kpi:hover {transform: translateY(-2px); background: rgba(255,255,255,.20);}
.kp-kpi-l {font-size: .82rem; font-weight: 600; color: #e6fff0;}
.kp-kpi-v {font-size: 2rem; font-weight: 800; line-height: 1.2; margin: .15rem 0; color: #fff; font-variant-numeric: tabular-nums;}
.kp-kpi-s {font-size: .78rem; color: #e6fff0;}
.kp-sr {position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap;}
/* count-up: each digit counts from 0 to its value (pure CSS) */
.kp-d {display: inline-block; counter-reset: kpd var(--kpd); animation: kp-count 1.3s cubic-bezier(.2,.7,.2,1) both;}
.kp-d::before {content: counter(kpd);}
.kp-d0 {--kpd: 0;} .kp-d1 {--kpd: 1;} .kp-d2 {--kpd: 2;} .kp-d3 {--kpd: 3;} .kp-d4 {--kpd: 4;}
.kp-d5 {--kpd: 5;} .kp-d6 {--kpd: 6;} .kp-d7 {--kpd: 7;} .kp-d8 {--kpd: 8;} .kp-d9 {--kpd: 9;}

/* guided tour */
.kp-dots {display: flex; gap: .35rem; margin: .1rem 0 .5rem;}
.kp-dot {width: 2rem; height: .4rem; border-radius: 99px; background: rgba(128,128,128,.35);}
.kp-dot-on {background: #2fa866;}
.kp-steptitle {font-size: 1.25rem; font-weight: 800; margin: 0 0 .2rem;}
/* under the hood */
.kp-hood {display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: .8rem;}
.kp-hood .kp-card {margin: 0;}

/* Streamlit widgets */
.stButton button, .stDownloadButton button, [data-testid="stFormSubmitButton"] button {border-radius: 12px; min-height: 2.75rem; font-weight: 600;
  transition: transform .12s ease, box-shadow .12s ease;}
.stButton button:hover, .stDownloadButton button:hover {transform: translateY(-1px); box-shadow: 0 4px 12px rgba(0,0,0,.18);}
[data-testid="stPageLink"] a {border-radius: 12px; min-height: 2.75rem; border: 1px solid var(--kp-line);}
[data-testid="stAlert"] {border-radius: 12px;}
[data-testid="stExpander"] {border-radius: 12px;}
[data-testid="stSidebar"] {border-right: 1px solid var(--kp-line);}
[data-testid="stSidebarNavLink"] {border-radius: 10px; min-height: 2.5rem;}
/* sidebar: language switch first, navigation below */
[data-testid="stSidebarContent"] {display: flex; flex-direction: column;}
[data-testid="stSidebarHeader"] {order: 0;} [data-testid="stSidebarUserContent"] {order: 1;} [data-testid="stSidebarNav"] {order: 2;}
.kp-brand {font-weight: 800; font-size: 1.25rem; letter-spacing: -0.01em; margin: 0 0 .2rem;}
.kp-brand-sub {font-size: .8rem; opacity: .8; margin-bottom: .6rem;}

/* keyboard focus */
a:focus-visible, button:focus-visible, input:focus-visible, textarea:focus-visible, select:focus-visible, summary:focus-visible,
[role="tab"]:focus-visible, [role="radio"]:focus-visible, [role="button"]:focus-visible, [tabindex]:focus-visible {
  outline: 3px solid var(--kp-focus) !important; outline-offset: 2px !important;}
label:has(input:focus-visible) {outline: 3px solid var(--kp-focus); outline-offset: 2px; border-radius: 8px;}

@media (prefers-reduced-motion: reduce) {
  .kp-d, .kp-hero {animation: none !important;}
  .kp-card, .kp-kpi, .stButton button {transition: none !important;}
}
@media (max-width: 900px) {
  .kp-hero-name {font-size: 1.8rem;}
}
@media (max-width: 640px) {
  .block-container, [data-testid="stMainBlockContainer"] {padding-left: .8rem; padding-right: .8rem; padding-top: 3.5rem !important;}
  [data-testid="stMetricValue"] {font-size: 1.3rem;}
  h1 {font-size: 1.6rem !important;} h2 {font-size: 1.3rem !important;}
  [data-testid="stHorizontalBlock"] {flex-wrap: wrap !important; gap: .6rem !important;}
  [data-testid="stColumn"] {flex: 1 1 100% !important; min-width: 100% !important; width: 100% !important;}
  .stButton button, .stDownloadButton button, [data-testid="stFormSubmitButton"] button, [data-testid="stPageLink"] a {min-height: 3rem; font-size: 1rem;}
  .stApp input, .stApp textarea {font-size: 16px !important;}
  [data-testid="stRadio"] label {min-height: 2.75rem; align-items: center;}
  .kp-hero {padding: 1.1rem 1rem; border-radius: 18px;}
  .kp-hero-name {font-size: 1.55rem;} .kp-hero-promise {font-size: .98rem;}
  .kp-kpis {grid-template-columns: repeat(2, 1fr); gap: .6rem;}
  .kp-kpi {padding: .65rem .75rem;} .kp-kpi-v {font-size: 1.55rem;}
  .kp-sec {font-size: 1.2rem;} .kp-big {font-size: 1.25rem;}
  .kp-dot {width: 1.3rem;}
}
</style>
"""


def inject_css():
    """Inject the design system once per run (called from main.py)."""
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(premium.CSS, unsafe_allow_html=True)   # premium look layered on top; content and widgets are unchanged


def lang() -> str:
    return st.session_state.get("kp_lang", "English")


def k(name: str) -> str:
    """Widget key that changes with the language, so switching language creates fresh widgets
    (avoids stale labels/options on keyed widgets)."""
    return f"{name}_{lang()}"


LOGO_SVG = (
    '<svg viewBox="0 0 48 48" width="30" height="30" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="KrishiPulse logo">'
    '<path d="M24 41V20" stroke="#fff" stroke-width="3" stroke-linecap="round" fill="none"/>'
    '<path d="M24 24C24 15 17 10 9 10c0 9 6 15 15 14z" fill="#fff"/>'
    '<path d="M24 19c0-8 6-13 15-13 0 8-6 14-15 13z" fill="#fff" fill-opacity=".85"/>'
    '<path d="M5 37h9l3-6 4 10 4-13 3 9h4l2-3h9" stroke="#f5c451" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>')


def brand_html() -> str:
    """Sidebar brand block: logo mark, wordmark and a short strong tagline."""
    tag = html.escape(L("Prices · Forecasts · Profit", "भाव · अंदाज · नफा"))
    return (f'<div class="kp-brand"><span class="kp-logo">{LOGO_SVG}</span>'
            f'<span class="kp-brand-text"><span class="kp-brand-name">Krishi<b>Pulse</b></span>'
            f'<span class="kp-tagline">{tag}</span></span></div>')


def L(en: str, mr: str) -> str:
    return mr if lang() == MR else en


def tag(kind: str, en: str, mr: str) -> str:
    """Small label: data (from source) | input (entered by user) | est (estimate). Static text only."""
    return f'<span class="kp-tag kp-{kind}">{L(en, mr)}</span>'


# ---------------------------------------------------------------- design-system helpers
def _md(s: str):
    st.markdown(s, unsafe_allow_html=True)


def chip(text: str, kind: str = "neutral", icon: str = "") -> str:
    """Rounded badge as HTML (escaped). kind: neutral | good | warn | bad | info."""
    ic = f'<span aria-hidden="true">{html.escape(icon)}</span>' if icon else ""
    return f'<span class="kp-chip kp-chip-{kind}">{ic}{html.escape(text)}</span>'


def chips(*items: str):
    """Render chips (strings from chip())."""
    if items:
        _md("".join(items))


def card_html(title: str, body: str = "", *, icon: str = "", tone: str = "", chips_html: str = "", foot: str = "",
              raw: bool = False) -> str:
    """Card markup. title/body/foot are escaped unless raw=True (then body must already be safe HTML)."""
    tone_cls = {"good": " kp-good", "warn": " kp-warnc", "bad": " kp-badc", "info": " kp-infoc"}.get(tone, "")
    ic = f'<span aria-hidden="true">{html.escape(icon)}</span>' if icon else ""
    body_h = body if raw else html.escape(body)
    t = f'<div class="kp-card-title">{ic}<span>{html.escape(title)}</span></div>' if title else ""
    f = f'<div class="kp-card-foot">{html.escape(foot)}</div>' if foot else ""
    return f'<div class="kp-card{tone_cls}">{t}{chips_html}<div class="kp-card-body">{body_h}</div>{f}</div>'


def card(title: str, body: str = "", **kw):
    """Render a rounded card with a soft shadow (see card_html for options)."""
    _md(card_html(title, body, **kw))


def _count_html(value: str) -> str:
    """Digits become CSS count-up spans; everything else is shown as-is. Screen readers get the plain value."""
    parts = []
    for ch in value:
        if ch.isascii() and ch.isdigit():
            parts.append(f'<span class="kp-d kp-d{ch}" aria-hidden="true"></span>')
        else:
            parts.append(f'<span aria-hidden="true">{html.escape(ch)}</span>')
    return f'<span class="kp-sr">{html.escape(value)}</span>{"".join(parts)}'


def kpi_html(label: str, value: str, sub: str = "", animate: bool = True) -> str:
    v = _count_html(value) if animate else html.escape(value)
    s = f'<div class="kp-kpi-s">{html.escape(sub)}</div>' if sub else ""
    return (f'<div class="kp-kpi" role="group"><div class="kp-kpi-l">{html.escape(label)}</div>'
            f'<div class="kp-kpi-v">{v}</div>{s}</div>')


def kpi_row(items, animate: bool = True):
    """Render KPI tiles (label, value, sub) in a responsive grid on the green gradient strip."""
    tiles = "".join(kpi_html(lb, v, s, animate) for lb, v, s in items)
    _md(f'<div class="kp-hero kp-hero-slim"><div class="kp-kpis">{tiles}</div></div>')


def kpi(label: str, value: str, sub: str = "", animate: bool = True):
    """A single KPI tile."""
    kpi_row([(label, value, sub)], animate=animate)


def hero(name: str, promise: str, kpis, chips_html: str = "", icon: str = ""):
    """Gradient banner with the app name, a one-line promise and KPI tiles (label, value, sub)."""
    ic = f'<span aria-hidden="true">{html.escape(icon)}</span> ' if icon else ""
    tiles = "".join(kpi_html(lb, v, s) for lb, v, s in kpis)
    _md(f'<section class="kp-hero" aria-label="{html.escape(name)}">{premium.hero_crops()}<div class="kp-hero-name">{ic}{html.escape(name)}</div>'
        f'<div class="kp-hero-promise">{html.escape(promise)}</div>{chips_html}<div class="kp-kpis">{tiles}</div></section>')


def section_header(en: str, mr: str, icon: str = "", sub_en: str = "", sub_mr: str = ""):
    """Section heading (h3) with a green underline; optional icon and one-line subtitle."""
    ic = f'<span class="kp-sec-ic" aria-hidden="true">{html.escape(icon)}</span>' if icon else ""
    sub = L(sub_en, sub_mr)
    _md(f'<h3 class="kp-sec">{ic}<span>{html.escape(L(en, mr))}</span></h3>'
        + (f'<p class="kp-sec-sub">{html.escape(sub)}</p>' if sub else ""))


import itertools
_CHART_IDS = itertools.count()


def chart(c, description: str = ""):
    """Show an Altair chart with the shared palette and readable labels; description is read by screen readers."""
    if description:
        c = c.properties(description=description)
    c = c.properties(padding={"left": 8, "right": 14, "top": 10, "bottom": 8})
    c = (c.configure(background="transparent")
          .configure_axis(labelFontSize=12, titleFontSize=12, gridOpacity=0.18, domainOpacity=0.45, tickOpacity=0.45)
          .configure_axisX(labelAngle=0, labelLimit=140)
          .configure_legend(orient="bottom", title=None, labelFontSize=12, columns=3, labelLimit=220, symbolType="stroke")
          .configure_scale(bandPaddingInner=0.38, bandPaddingOuter=0.2)
          .configure_view(stroke=None)
          .configure_range(category=PALETTE))
    with st.container(border=True, key=f"kp-chartbox-{next(_CHART_IDS)}"):
        st.altair_chart(c, width="stretch")


# ---------------------------------------------------------------- guided tour
# (page path, English title, Marathi title, icon, English text, Marathi text)
TOUR = [
    ("views/prices.py", "Mandi Prices", "बाजारभाव", "💹",
     "See the latest price in every mandi for your crop and how prices moved over the last 90 days.",
     "तुमच्या पिकासाठी प्रत्येक बाजारातील ताजा भाव व गेल्या ९० दिवसांतील भावाची हालचाल पहा."),
    ("app.py", "Price Forecast", "भाव अंदाज", "📈",
     "Pick a crop and mandi to see the forecast, the likely range and how accurate past forecasts were. Try the 7 and 14 day options in the top bar.",
     "पीक व बाजार निवडा आणि अंदाज, संभाव्य श्रेणी व मागील अंदाज किती अचूक होते ते पहा. वरील पट्टीत ७ व १४ दिवसांचे पर्याय वापरून पहा."),
    ("views/navigator.py", "Mandi Profit Navigator", "बाजार नफा मार्गदर्शक", "🧭",
     "Enter your quantity and transport cost to compare the estimated net money across mandis. A cost you leave blank stays unknown, never zero.",
     "प्रमाण व वाहतूक खर्च भरा आणि बाजारांतील अंदाजे निव्वळ मिळकतीची तुलना करा. रिकामा ठेवलेला खर्च 'अज्ञात' राहतो, शून्य नाही."),
    ("views/simulator.py", "Sell Decision Simulator", "विक्री निर्णय सिम्युलेटर", "🧮",
     "Compare selling today, after 7 or 14 days, or in two parts, with a range based on past forecast errors. It is a what-if tool, not advice.",
     "आज, ७ किंवा १४ दिवसांनी किंवा दोन भागांत विक्री करण्याची तुलना करा; मागील अंदाज-चुकांवर आधारित श्रेणीसह. हे 'काय झाले तर' साधन आहे, सल्ला नाही."),
    ("views/alerts.py", "Alerts", "सूचना", "🔔",
     "Set price rules and see which ones the latest data triggers, plus a daily market summary you can download.",
     "भावाचे नियम ठरवा, ताज्या माहितीनुसार कोणते लागू झाले ते पहा व दैनिक बाजार सारांश डाउनलोड करा."),
    ("views/assistant.py", "AI Assistant", "एआय सहाय्यक", "💬",
     "Ask in plain language, for example the best mandi for soybean. Answers come only from KrishiPulse data; if data is missing, it says so.",
     "सोप्या भाषेत विचारा, उदा. सोयाबीनसाठी सर्वोत्तम बाजार. उत्तरे फक्त कृषीपल्स डेटावरून येतात; माहिती नसल्यास तसे सांगितले जाते."),
    ("views/whatsapp.py", "WhatsApp Assistant", "व्हॉट्सअ‍ॅप सहाय्यक", "📲",
     "See how farmers would ask on WhatsApp and how the free message allowance is protected. The simulation sends nothing real.",
     "शेतकरी व्हॉट्सअ‍ॅपवर कसे विचारतील आणि मोफत मेसेज मर्यादा कशी सांभाळली जाते ते पहा. सिम्युलेशन प्रत्यक्ष काहीही पाठवत नाही."),
]


def _tour_set(step):
    st.session_state["kp_tour"] = step


def tour_start_button():
    """'Start guided demo' button (Dashboard). The step lives in st.session_state['kp_tour']."""
    st.button(L("Start guided demo", "मार्गदर्शित डेमो सुरू करा"), key=k("tour_start"), type="primary",
              width="stretch", on_click=_tour_set, args=(0,))


def page_link(path: str, label: str, icon: str = ""):
    try:
        st.page_link(path, label=label, icon=icon or None)
    except Exception:  # page not registered (e.g. a view run on its own): fall back to plain text
        st.caption(L(f"Open “{label}” from the sidebar.", f"साइडबारमधून “{label}” उघडा."))


def guided_tour():
    """Numbered tour panel with Back / Next and a link to each page. Renders nothing unless started."""
    step = st.session_state.get("kp_tour")
    if step is None:
        return
    n = len(TOUR)
    step = max(0, min(int(step), n - 1))
    path, en, mr, icon, ten, tmr = TOUR[step]
    of = L(f"Step {step + 1} of {n}", f"पायरी {step + 1} / {n}")
    dots = "".join('<span class="kp-dot%s"></span>' % (" kp-dot-on" if i <= step else "") for i in range(n))
    title = html.escape(f"{step + 1}. {L(en, mr)}")
    with st.container(border=True, key="kp-card-tour"):
        _md(f'<div class="kp-dots" role="img" aria-label="{html.escape(of)}">{dots}</div>'
            f'<div class="kp-steptitle"><span aria-hidden="true">{icon}</span> {title}</div>')
        st.write(L(ten, tmr))
        page_link(path, L(f"Open {en}", f"{mr} उघडा"), icon)
        b1, b2, b3 = st.columns(3)
        b1.button(L("Back", "मागे"), key=k("tour_back"), disabled=step == 0, width="stretch", on_click=_tour_set, args=(step - 1,))
        if step < n - 1:
            b2.button(L("Next", "पुढे"), key=k("tour_next"), type="primary", width="stretch", on_click=_tour_set, args=(step + 1,))
        else:
            b2.button(L("Finish", "पूर्ण"), key=k("tour_finish"), type="primary", width="stretch", on_click=_tour_set, args=(None,))
        b3.button(L("Close tour", "डेमो बंद करा"), key=k("tour_close"), width="stretch", on_click=_tour_set, args=(None,))
        st.caption(of + ". " + L("Your place is kept while you visit a page; come back to the Dashboard to continue.",
                                 "पान पाहताना तुमची जागा लक्षात राहते; पुढे जाण्यासाठी डॅशबोर्डवर परत या."))


def tour_sidebar_hint():
    """While a tour is running, offer a one-click way back to it from any page (sidebar)."""
    step = st.session_state.get("kp_tour")
    if step is None:
        return
    n = len(TOUR)
    i = min(int(step), n - 1) + 1
    st.sidebar.caption(L(f"Guided demo: step {i} of {n}", f"मार्गदर्शित डेमो: पायरी {i} / {n}"))
    try:
        st.sidebar.page_link("views/dashboard.py", label=L("Continue the tour", "डेमो पुढे चालू ठेवा"), icon="🧭")
    except Exception:
        pass


# ---------------------------------------------------------------- "Under the hood"
def under_the_hood(b: Bundle):
    """What KrishiPulse really uses on Databricks. Every item exists in this repo (notebooks/, app/app.yaml, docs/)."""
    live = b.source == "databricks"
    if live:
        src = chip(L("Reading live Delta tables via the SQL warehouse", "SQL वेअरहाऊसद्वारे थेट डेल्टा टेबल्स वाचत आहे"), "good", "🟢")
    else:
        src = chip(L("This session: bundled demo CSVs (no SQL warehouse connected)",
                     "या सत्रात: सोबतचे डेमो CSV (SQL वेअरहाऊस जोडलेले नाही)"), "warn", "🟡")
    cat = f"{_data.CATALOG}.{_data.SCHEMA}"
    items = [
        ("🗄️", L("Unity Catalog Delta tables", "युनिटी कॅटलॉग डेल्टा टेबल्स"),
         L(f"prices_clean, forecasts, model_scores, forecast_facts and advisories in {cat}.",
           f"{cat} मध्ये prices_clean, forecasts, model_scores, forecast_facts व advisories.")),
        ("🧪", "MLflow",
         L("Every crop × mandi forecast run logs MAE, RMSE, MAPE and parameters (notebook 02).",
           "प्रत्येक पीक × बाजार अंदाजाचे MAE, RMSE, MAPE व पॅरामीटर्स नोंदवले जातात (नोटबुक 02).")),
        ("🧠", L("Foundation Model API", "फाउंडेशन मॉडेल API"),
         L("Plain-language summaries (notebook 03). If the endpoint is unavailable a rule-based template is used; "
           "the bundled demo summaries come from that template.",
           "सोप्या भाषेतील सारांश (नोटबुक 03). एंडपॉइंट उपलब्ध नसल्यास नियमांवर आधारित साचा वापरला जातो; "
           "सोबतच्या डेमो डेटातील सारांश साच्यातून आहेत.")),
        ("🚀", "Databricks App",
         L("This app is deployed as a Databricks App (app/app.yaml).", "हे अ‍ॅप Databricks App म्हणून चालते (app/app.yaml).")),
        ("🏭", "SQL warehouse",
         L("The app reads the Delta tables through a SQL warehouse and, if it cannot, falls back to demo CSVs and says so.",
           "अ‍ॅप SQL वेअरहाऊसद्वारे डेल्टा टेबल्स वाचते; ते शक्य नसल्यास डेमो CSV वापरते व तसे सांगते.")),
        ("🤖", L("Built with IBM Bob", "IBM Bob सह तयार केले"),
         L("See docs/BOB_USAGE.md for exactly what Bob did.", "Bob ने नेमके काय केले ते docs/BOB_USAGE.md मध्ये पहा.")),
    ]
    _md(src)
    _md('<div class="kp-hood">' + "".join(card_html(t, body, icon=ic) for ic, t, body in items) + "</div>")


# ---------------------------------------------------------------- formatting and data
def inr(v, dec: int = 0) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"₹{v:,.{dec}f}"


def pct(v) -> str:
    return "—" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:+.1f}%"


@st.cache_data(ttl=600, show_spinner="Loading data… / डेटा लोड होत आहे…")
def bundle() -> Bundle:
    return load_bundle()


@st.cache_resource
def weather_client() -> WeatherClient:
    return WeatherClient()


def profile() -> dict:
    if "kp_profile" not in st.session_state:
        loaded = None
        d = os.getenv("KP_PROFILE_DIR")
        if d:
            pid = st.session_state.setdefault("kp_pid", prof.ProfileStore.new_id())
            try:
                loaded = prof.ProfileStore(d).load(pid)
            except Exception:
                loaded = None
        st.session_state["kp_profile"] = loaded or prof.default_profile()
    return st.session_state["kp_profile"]


def data_banner(b: Bundle):
    """Always tell the user what the numbers are: source, freshness, and whether data is synthetic."""
    last = pd.to_datetime(b.prices["date"]).max().date().isoformat()
    badges = []
    if b.synthetic:
        badges.append(chip(L("Synthetic demo data", "कृत्रिम डेमो डेटा"), "warn", "⚠️"))
    if b.source == "databricks":
        badges.append(chip(L("Databricks Delta tables", "Databricks डेल्टा टेबल्स"), "good", "🟢"))
    chips(*badges)
    st.caption(f"{L('Data source', 'डेटा स्रोत')}: **{b.source_label}** · "
               f"{L('latest price date', 'ताजी भावाची तारीख')}: **{last}** · "
               f"{L('loaded', 'लोड केले')}: {b.loaded_at}")
    if b.synthetic:
        st.warning(L("These prices are synthetic sample data for demonstration. They are not real mandi prices.",
                     "हे भाव प्रात्यक्षिकासाठीचा नमुना (कृत्रिम) डेटा आहे. हे खरे बाजारभाव नाहीत."))
    for n in b.notes:
        if "synthetic" not in n.lower():
            st.info(n)


def page_title(en: str, mr: str, icon: str = ""):
    st.title(f"{icon} {L(en, mr)}".strip())
    _md(premium.scene(icon))   # decorative crop strip under every page title


def ai_orb():
    """Header of the AI Assistant page (decorative; the page text and widgets are unchanged)."""
    _md(premium.ai_orb(L("KrishiPulse AI", "कृषीपल्स एआय"),
                       L("Your mandi companion: ask in English or Marathi and get answers from KrishiPulse data only.",
                         "तुमचा बाजार सोबती: मराठी किंवा इंग्रजीत विचारा, उत्तरे फक्त कृषीपल्स डेटावरून."),
                       L("Online · data-grounded", "ऑनलाइन · डेटावर आधारित")))


def footer():
    _md(premium.footer(L("Mandi prices and decisions for farmers", "शेतकऱ्यांसाठी बाजारभाव व निर्णय"),
                       L("Forecasts are estimates, not guarantees. Open source, MIT licence.",
                         "अंदाज हे अंदाज आहेत, हमी नाही. ओपन सोर्स, MIT परवाना.")))


def empty_state(en: str, mr: str):
    st.info(L(en, mr), icon="📭")


def default_crop_index(options, p=None):
    p = p or profile()
    for c in p.get("crops", []):
        if c in options:
            return list(options).index(c)
    return 0


def default_mandi_index(options, p=None):
    p = p or profile()
    for m in p.get("mandis", []):
        if m in options:
            return list(options).index(m)
    return 0


def csv_button(df: pd.DataFrame, label_en: str, label_mr: str, filename: str, key: str):
    st.download_button(L(label_en, label_mr), df.to_csv(index=False).encode("utf-8-sig"),
                       file_name=filename, mime="text/csv", key=key)


def crop_name(c: str) -> str:
    mr = {"Cotton": "कापूस", "Soyabean": "सोयाबीन", "Tur (Arhar)": "तूर", "Gram (Chana)": "हरभरा"}
    return mr.get(c, c) if lang() == MR else c


def mandi_name(m: str) -> str:
    mr = {"Amravati": "अमरावती", "Achalpur": "अचलपूर", "Daryapur": "दर्यापूर", "Akola": "अकोला",
          "Yavatmal": "यवतमाळ", "Washim": "वाशिम"}
    return mr.get(m, m) if lang() == MR else m
