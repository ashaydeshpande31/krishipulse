"""Shared Streamlit helpers: language, formatting, cached data, banners, light CSS."""
from __future__ import annotations

import math
import os

import pandas as pd
import streamlit as st

from . import profile as prof
from .data import Bundle, load_bundle
from .weather import WeatherClient

LANGS = ["English", "मराठी"]
MR = "मराठी"

CSS = """
<style>
.block-container {padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1200px;}
h1, h2, h3 {letter-spacing: -0.01em;}
[data-testid="stMetricValue"] {font-size: 1.55rem;}
.kp-tag {display:inline-block; padding:1px 8px; border-radius:10px; font-size:.72rem; font-weight:600; margin-right:6px;}
.kp-data {background:#1b3a2a; color:#9be3b4;}
.kp-input {background:#1d2f4a; color:#a9c8f5;}
.kp-est {background:#4a3a14; color:#f3d58a;}
.kp-warn {background:#4a1d1d; color:#f5b0b0;}
@media (max-width: 640px) {
  .block-container {padding-left: .8rem; padding-right: .8rem; padding-top: 1.2rem;}
  [data-testid="stMetricValue"] {font-size: 1.25rem;}
  h1 {font-size: 1.6rem !important;} h2 {font-size: 1.3rem !important;}
}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def lang() -> str:
    return st.session_state.get("kp_lang", "English")


def k(name: str) -> str:
    """Widget key that changes with the language, so switching language creates fresh widgets
    (avoids stale labels/options on keyed widgets)."""
    return f"{name}_{lang()}"


def L(en: str, mr: str) -> str:
    return mr if lang() == MR else en


def tag(kind: str, en: str, mr: str) -> str:
    """Small label: data (from source) | input (entered by user) | est (estimate). Static text only."""
    return f'<span class="kp-tag kp-{kind}">{L(en, mr)}</span>'


def inr(v, dec: int = 0) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"₹{v:,.{dec}f}"


def pct(v) -> str:
    return "—" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:+.1f}%"


@st.cache_data(ttl=600, show_spinner=False)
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


def empty_state(en: str, mr: str):
    st.info(L(en, mr))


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
