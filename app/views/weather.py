import altair as alt
import pandas as pd
import streamlit as st

from kplib import ui, weather
from kplib.ui import L

b = ui.bundle()
p = ui.profile()
ui.page_title("Weather Intelligence", "हवामान माहिती", "🌦️")
st.caption(L("Current weather and a 7-day outlook for Vidarbha mandi towns, from Open-Meteo.",
             "विदर्भातील बाजार शहरांसाठी सध्याचे हवामान व ७ दिवसांचा अंदाज (Open-Meteo)."))

locs = list(weather.LOCATIONS)
default = p.get("district") if p.get("district") in locs else (p.get("mandis") or [locs[0]])[0]
loc = st.selectbox(L("Location", "ठिकाण"), locs, index=locs.index(default) if default in locs else 0, format_func=ui.mandi_name)
lat, lon = weather.LOCATIONS[loc]
st.caption(L(f"Approximate town coordinates: {lat}, {lon}", f"शहराचे अंदाजे निर्देशांक: {lat}, {lon}"))

with st.spinner(L("Fetching the latest weather…", "ताजे हवामान मिळवत आहे…")):
    res = ui.weather_client().forecast(lat, lon)
data, is_demo = res.data, False
if res.status in ("ok",):
    st.success(L("Live data", "थेट माहिती"))
elif res.status == "stale":
    st.warning(L("Live service unreachable; showing the last successful reading (may be outdated).", "थेट सेवा उपलब्ध नाही; शेवटची यशस्वी माहिती दाखवत आहे (जुनी असू शकते)."))
else:
    reason = L("rate limit reached", "विनंती मर्यादा संपली") if res.status == "rate_limited" else L("service unreachable", "सेवा उपलब्ध नाही")
    st.error(L(f"Live weather is unavailable ({reason}). No live values can be shown.", f"थेट हवामान उपलब्ध नाही ({reason}). थेट आकडे दाखवता येत नाहीत."))
    if st.toggle(L("Show a labelled DEMO sample so I can see the layout", "मांडणी पाहण्यासाठी 'डेमो नमुना' दाखवा"), value=False):
        data, is_demo = weather.demo_weather(), True
        st.warning(L("DEMO SAMPLE — these are not real weather values.", "डेमो नमुना — हे खरे हवामान आकडे नाहीत."))

if data is None:
    st.stop()
cur = data["current"]
m = st.columns(4)
m[0].metric(L("Temperature", "तापमान"), "—" if cur["temperature_c"] is None else f"{cur['temperature_c']:.1f} °C")
m[1].metric(L("Humidity", "आर्द्रता"), "—" if cur["humidity_pct"] is None else f"{cur['humidity_pct']:.0f} %")
m[2].metric(L("Rain (now)", "पाऊस (आता)"), "—" if cur["rain_mm"] is None else f"{cur['rain_mm']:.1f} mm")
m[3].metric(L("Wind", "वारा"), "—" if cur["wind_kmh"] is None else f"{cur['wind_kmh']:.0f} km/h")
if is_demo:
    st.caption(L("Source: demo sample (not real).", "स्रोत: डेमो नमुना (खरा नाही)."))
else:
    ts = pd.Timestamp(res.fetched_at, unit="s", tz="UTC").strftime("%Y-%m-%d %H:%M UTC") if res.fetched_at else "—"
    st.caption(f"{L('Source', 'स्रोत')}: {res.source} · {L('fetched', 'मिळवले')}: {ts} · {L('observation time', 'निरीक्षण वेळ')}: {cur.get('time') or '—'}")
    for w in res.warnings:
        st.caption("⚠ " + w)

d = data["daily"]
if len(d):
    ui.section_header("7-day outlook", "७ दिवसांचा अंदाज", "🗓️")
    t = d.melt("date", ["tmax_c", "tmin_c"], var_name="k", value_name="temp")
    t["k"] = t["k"].map({"tmax_c": L("Max °C", "कमाल °C"), "tmin_c": L("Min °C", "किमान °C")})
    c1, c2 = st.columns(2)
    with c1:
        ui.chart(alt.Chart(t).mark_line(point=True, strokeWidth=2.5).encode(x=alt.X("date:T", title=None), y=alt.Y("temp:Q", title="°C", scale=alt.Scale(zero=False)),
                                                                           color=alt.Color("k:N", title=None)).properties(height=260),
                 L("Line chart of daily maximum and minimum temperature for the next 7 days.", "पुढील ७ दिवसांच्या दैनिक कमाल व किमान तापमानाचा रेषा आलेख."))
    with c2:
        ui.chart(alt.Chart(d).mark_bar(color=ui.BLUE, cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(x=alt.X("date:T", title=None), y=alt.Y("rain_mm:Q", title="mm")).properties(height=260),
                 L("Bar chart of expected daily rain for the next 7 days.", "पुढील ७ दिवसांच्या अपेक्षित दैनिक पावसाचा स्तंभ आलेख."))
    st.caption(L("Left: daily max and min temperature. Right: expected daily rain.", "डावीकडे: दैनिक कमाल व किमान तापमान. उजवीकडे: अपेक्षित दैनिक पाऊस."))
    rain = d["rain_mm"].fillna(0)
    if rain.sum() >= 10:
        st.info(L(f"About {rain.sum():.0f} mm of rain is expected over the next 7 days. If you plan to store or move produce, protect it from moisture.",
                  f"पुढील ७ दिवसांत सुमारे {rain.sum():.0f} मिमी पाऊस अपेक्षित आहे. माल साठवणार किंवा वाहून नेणार असाल तर ओलाव्यापासून जपा."))

ui.section_header("Weather and prices", "हवामान आणि भाव", "🌾")
if b.synthetic:
    st.info(L("The price data in this app is synthetic sample data, so no relationship between weather and prices is calculated. "
              "With real historical prices this page can show an association — but association is not causation.",
              "या अ‍ॅपमधील भाव कृत्रिम नमुना डेटा आहे, त्यामुळे हवामान-भाव संबंध मोजलेला नाही. खरे ऐतिहासिक भाव असताना तो दाखवता येईल — पण संबंध म्हणजे कारण नव्हे."))
else:
    crop = st.selectbox(L("Crop", "पीक"), b.crops, format_func=ui.crop_name, key=ui.k("w_crop"))
    end = pd.Timestamp.today().normalize()
    h = ui.weather_client().history(lat, lon, (end - pd.Timedelta(days=540)).date().isoformat(), (end - pd.Timedelta(days=2)).date().isoformat())
    s = b.prices[(b.prices["commodity"] == crop) & (b.prices["market"] == loc)].groupby("date")["modal_price"].mean().sort_index()
    if h.status not in ("ok", "stale"):
        st.warning(L("Historical weather is unavailable right now.", "ऐतिहासिक हवामान सध्या उपलब्ध नाही."))
    else:
        r = weather.weather_price_association(s, h.data)
        if r["status"] == "ok":
            st.metric(L("Rain vs next-week price change (Spearman ρ)", "पाऊस व पुढील आठवड्याचा भाव बदल (Spearman ρ)"), f"{r['rho']:+.2f}", help=f"n = {r['n']} weeks")
        st.caption(r["note"])
