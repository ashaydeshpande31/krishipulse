"""Premium look for KrishiPulse: deep-emerald and gold theme, glass cards, crop scenes and the AI assistant orb.

Purely visual. Nothing here reads data, removes content or changes a widget: `CSS` is added after the base design
system, and the small HTML pieces are decorative (aria-hidden) so screen readers and tests see the same page.
"""
from __future__ import annotations

import html

CROPS = ("🌾", "🌱", "🫘", "🌿")

CSS = """
<style>
@keyframes kp-float {0%,100% {transform: translateY(0) rotate(-3deg);} 50% {transform: translateY(-9px) rotate(3deg);}}
@keyframes kp-sway {0%,100% {transform: rotate(-4deg);} 50% {transform: rotate(4deg);}}
@keyframes kp-ring {0% {transform: scale(.55); opacity: .75;} 100% {transform: scale(1.5); opacity: 0;}}
@keyframes kp-shine {0% {transform: translateX(-120%);} 60%,100% {transform: translateX(220%);}}
@keyframes kp-marquee {from {transform: translateX(0);} to {transform: translateX(-50%);}}
@keyframes kp-glow {0%,100% {box-shadow: 0 0 0 0 rgba(245,196,81,.0), 0 0 26px rgba(52,211,153,.35);}
  50% {box-shadow: 0 0 0 6px rgba(245,196,81,.10), 0 0 40px rgba(52,211,153,.55);}}
@keyframes kp-dots {0%,80%,100% {opacity: .25; transform: scale(.7);} 40% {opacity: 1; transform: scale(1);}}

:root {
  --kp-ink: #06110c; --kp-panel: #0d1f16; --kp-mint: #34d399; --kp-emerald: #10b981; --kp-gold: #f5c451;
  --kp-cotton: #f7fbf8; --kp-line: rgba(52,211,153,.20); --kp-card: rgba(255,255,255,.045);
  --kp-shadow: 0 1px 0 rgba(255,255,255,.05) inset, 0 14px 34px rgba(0,0,0,.38);
}

/* ---- canvas: deep field green with soft emerald and gold light ---- */
.stApp {
  background:
    radial-gradient(900px 520px at 88% -8%, rgba(245,196,81,.15), transparent 62%),
    radial-gradient(820px 620px at -8% 6%, rgba(16,185,129,.20), transparent 62%),
    radial-gradient(760px 520px at 55% 118%, rgba(16,185,129,.13), transparent 62%),
    #06110c !important;
  background-attachment: fixed !important;
}
[data-testid="stHeader"] {background: transparent !important;}
::selection {background: rgba(245,196,81,.35);}
* {scrollbar-width: thin; scrollbar-color: rgba(52,211,153,.35) transparent;}

/* ---- headings ---- */
[data-testid="stHeading"] h1, h1 {color: #f7fbf8; font-weight: 800; text-shadow: 0 2px 22px rgba(245,196,81,.30);}  /* solid colour keeps emoji in full colour */
h2, h3 {color: #eafaf0;}
.kp-sec {border-bottom: 0; position: relative; padding-bottom: .55rem;}
.kp-sec::after {content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 3px; border-radius: 3px;
  background: linear-gradient(90deg, var(--kp-mint), var(--kp-gold) 40%, rgba(245,196,81,0));}

/* ---- sidebar ---- */
[data-testid="stSidebar"] {background: linear-gradient(185deg, #0b2418 0%, #07150d 60%, #050e09 100%) !important;
  border-right: 1px solid var(--kp-line) !important; box-shadow: 8px 0 30px rgba(0,0,0,.35);}
[data-testid="stSidebarNavLink"] {border: 1px solid transparent; transition: background .18s ease, border-color .18s ease, transform .18s ease;}
[data-testid="stSidebarNavLink"]:hover {background: rgba(52,211,153,.10) !important; border-color: var(--kp-line); transform: translateX(3px);}
[data-testid="stSidebarNavLink"][aria-current="page"] {
  background: linear-gradient(90deg, rgba(52,211,153,.22), rgba(245,196,81,.10)) !important; border-color: rgba(245,196,81,.45);
  box-shadow: 0 0 18px rgba(52,211,153,.18); font-weight: 700;}
.kp-brand {display: flex; align-items: center; gap: .6rem; font-size: 1.35rem;}
.kp-logo {display: inline-flex; width: 2.5rem; height: 2.5rem; border-radius: 14px; align-items: center; justify-content: center; font-size: 1.4rem;
  background: linear-gradient(145deg, #34d399, #0f8f55 60%, #f5c451 140%); box-shadow: 0 6px 18px rgba(16,185,129,.45); animation: kp-glow 4s ease-in-out infinite;}

.kp-brand {gap: .75rem; margin: .2rem 0 1.4rem; padding-bottom: 1rem; border-bottom: 1px solid var(--kp-line);}
.kp-brand-text {display: flex; flex-direction: column; line-height: 1.15;}
.kp-brand-name {font-size: 1.45rem; font-weight: 800; letter-spacing: -.02em; color: #f7fbf8;}
.kp-brand-name b {color: #34d399; font-weight: 800;}
.kp-tagline {margin-top: .25rem; white-space: nowrap; font-size: .66rem; font-weight: 800; letter-spacing: .09em; text-transform: uppercase; color: var(--kp-gold);}
.kp-logo {width: 2.9rem; height: 2.9rem; flex: none;}
[data-testid="stSidebarUserContent"] {padding-bottom: 0 !important;} [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] {gap: 0;}
[data-testid="stSidebarNav"] {margin-top: .2rem;} [data-testid="stSidebarNav"] ul {padding-top: 0;}

/* ---- top bar: language + page controls ---- */
.st-key-kp-topbar {gap: .4rem 1.6rem !important; flex-wrap: wrap; align-items: center; width: fit-content; max-width: 100%; padding: .4rem 1rem;
  border: 1px solid var(--kp-line); border-radius: 18px; background: linear-gradient(150deg, rgba(255,255,255,.07), rgba(255,255,255,.02));
  box-shadow: 0 6px 20px rgba(0,0,0,.28); margin-bottom: .6rem;}
.st-key-kp-topbar [data-testid="stRadio"] {display: flex; flex-direction: row; align-items: center; gap: .8rem; width: auto;}
.st-key-kp-topbar [data-testid="stRadio"] > label {margin: 0; min-height: 0;}
.st-key-kp-topbar [data-testid="stRadio"] label p {font-size: .82rem; font-weight: 700; color: #b4d1c0;}
.st-key-kp-topbar [role="radiogroup"] {gap: 1rem;}
.st-key-kp-topbar [data-testid="stElementContainer"] {width: auto;}

/* language box in the sidebar, between the logo and the page list */
.st-key-kp-langbox {border: 1px solid var(--kp-line) !important; border-radius: 14px !important; padding: .55rem .8rem .35rem !important; margin: 0 0 .9rem;
  background: linear-gradient(150deg, rgba(255,255,255,.07), rgba(255,255,255,.02));}
.st-key-kp-langbox:hover {transform: none;}
.st-key-kp-langbox [data-testid="stRadio"] label p {font-size: .8rem; font-weight: 700; color: #b4d1c0;}
.st-key-kp-langbox [role="radiogroup"] {gap: 1.2rem;}

/* ---- glass cards ---- */
.kp-card, [class*="st-key-kp-card"], [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {
  background: linear-gradient(150deg, rgba(255,255,255,.07), rgba(255,255,255,.02)) !important;
  border: 1px solid var(--kp-line) !important; box-shadow: var(--kp-shadow) !important; backdrop-filter: blur(10px);}
.kp-card:hover, [class*="st-key-kp-card"]:hover {border-color: rgba(245,196,81,.55) !important;
  box-shadow: 0 0 0 1px rgba(245,196,81,.15), 0 18px 40px rgba(0,0,0,.45) !important;}
.kp-good {border-left: 6px solid #34d399 !important;} .kp-warnc {border-left: 6px solid #f5c451 !important;}
[data-testid="stMetric"] {background: linear-gradient(150deg, rgba(52,211,153,.12), rgba(255,255,255,.02)); border: 1px solid var(--kp-line);
  border-radius: 16px; padding: .8rem 1rem; box-shadow: var(--kp-shadow);}
[data-testid="stMetricValue"] {background: linear-gradient(90deg, #f7fbf8, #f5c451); -webkit-background-clip: text; background-clip: text;
  -webkit-text-fill-color: transparent; font-weight: 800;}

/* ---- hero ---- */
.kp-hero {background:
    radial-gradient(520px 260px at 92% 0%, rgba(245,196,81,.38), transparent 66%),
    radial-gradient(480px 300px at 0% 100%, rgba(52,211,153,.30), transparent 66%),
    linear-gradient(135deg, #052e1c 0%, #0a4a2e 50%, #0f7a47 100%) !important;
  border: 1px solid rgba(245,196,81,.35); box-shadow: 0 22px 60px rgba(0,0,0,.5), 0 0 0 1px rgba(255,255,255,.04) inset !important;}
.kp-hero::after {display: none;}
.kp-hero-name {color: #fff; text-shadow: 0 2px 22px rgba(245,196,81,.35);}
.kp-hero-crops {position: absolute; right: 1.2rem; top: .8rem; display: flex; gap: .5rem; z-index: 0; pointer-events: none;}
.kp-hero-crops span {font-size: 2.4rem; filter: drop-shadow(0 6px 10px rgba(0,0,0,.4)); animation: kp-float 5s ease-in-out infinite;}
.kp-hero-crops span:nth-child(2) {animation-delay: -1.2s;} .kp-hero-crops span:nth-child(3) {animation-delay: -2.4s;} .kp-hero-crops span:nth-child(4) {animation-delay: -3.4s;}
.kp-kpi {backdrop-filter: blur(8px); background: linear-gradient(150deg, rgba(255,255,255,.17), rgba(255,255,255,.06)); position: relative; overflow: hidden;}
.kp-kpi::after {content: ""; position: absolute; inset: 0; width: 40%; background: linear-gradient(100deg, transparent, rgba(255,255,255,.22), transparent);
  transform: translateX(-120%); animation: kp-shine 6s ease-in-out infinite;}
.kp-kpi-v {background: linear-gradient(90deg, #fff, #f9e6a8); -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent;}

/* ---- crop scene under every page title ---- */
.kp-scene {position: relative; height: 104px; margin: .2rem 0 1.1rem; border-radius: 22px; overflow: hidden;
  border: 1px solid var(--kp-line); background: linear-gradient(180deg, rgba(245,196,81,.16), rgba(16,185,129,.10) 55%, rgba(6,17,12,.0));
  box-shadow: var(--kp-shadow);}
.kp-scene svg {position: absolute; inset: 0; width: 100%; height: 100%;}
.kp-scene-badge {position: absolute; left: 1rem; top: .8rem; width: 3.3rem; height: 3.3rem; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; font-size: 1.7rem; background: radial-gradient(circle at 30% 25%, rgba(255,255,255,.35), rgba(245,196,81,.25) 60%, rgba(16,185,129,.25));
  border: 1px solid rgba(245,196,81,.55); animation: kp-glow 4.5s ease-in-out infinite; z-index: 2;}
.kp-scene-crops {position: absolute; right: 1rem; bottom: .3rem; display: flex; gap: .25rem; z-index: 2;}
.kp-scene-crops span {font-size: 1.8rem; transform-origin: 50% 100%; animation: kp-sway 4.5s ease-in-out infinite; filter: drop-shadow(0 4px 6px rgba(0,0,0,.45));}
.kp-scene-crops span:nth-child(2) {animation-delay: -1s;} .kp-scene-crops span:nth-child(3) {animation-delay: -2s;} .kp-scene-crops span:nth-child(4) {animation-delay: -3s;}
.kp-ticker {position: absolute; left: 5.4rem; right: 11rem; top: .95rem; overflow: hidden; white-space: nowrap; z-index: 2;
  mask-image: linear-gradient(90deg, transparent, #000 9%, #000 92%, transparent); -webkit-mask-image: linear-gradient(90deg, transparent, #000 9%, #000 92%, transparent);}
.kp-ticker-in {display: inline-block; padding-left: 1.8rem; animation: kp-marquee 34s linear infinite; font-size: .82rem; font-weight: 700; letter-spacing: .06em; color: #f3e4b0; text-transform: uppercase;}
.kp-ticker-in i {font-style: normal; color: var(--kp-mint); padding: 0 .9rem;}

/* ---- buttons, inputs ---- */
[data-testid^="stBaseButton-primary"] {background: linear-gradient(135deg, #34d399, #10b981) !important; color: #04150d !important; font-weight: 800 !important;
  border: 0 !important; box-shadow: 0 8px 22px rgba(16,185,129,.40);}
[data-testid^="stBaseButton-primary"]:hover {filter: brightness(1.08); box-shadow: 0 10px 28px rgba(245,196,81,.35);}
[data-testid="stBaseButton-secondary"] {background: linear-gradient(150deg, rgba(255,255,255,.07), rgba(255,255,255,.02)) !important;
  border: 1px solid var(--kp-line) !important; color: #eafaf0 !important;}
[data-testid="stBaseButton-secondary"]:hover {border-color: rgba(245,196,81,.6) !important; box-shadow: 0 8px 22px rgba(0,0,0,.35), 0 0 0 1px rgba(245,196,81,.2);}
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="textarea"], .stNumberInput input {
  background: rgba(255,255,255,.05) !important; border-color: var(--kp-line) !important; border-radius: 12px !important;}
[data-baseweb="tab-list"] {gap: .3rem;} [data-baseweb="tab"] {border-radius: 12px 12px 0 0; padding: .5rem 1rem;}
[data-baseweb="tab"][aria-selected="true"] {background: rgba(52,211,153,.14); color: #f5c451 !important;}
[data-baseweb="tab-highlight"] {background: linear-gradient(90deg, var(--kp-mint), var(--kp-gold)) !important; height: 3px !important;}
[data-testid="stExpander"] {background: rgba(255,255,255,.035); border: 1px solid var(--kp-line) !important; border-radius: 14px;}
[data-testid="stDataFrame"] {border: 1px solid var(--kp-line); border-radius: 14px; overflow: hidden;}
[data-testid="stAlert"] {backdrop-filter: blur(6px);}
[data-testid="stSpinner"] p {background: linear-gradient(90deg, #f5c451, #34d399, #f5c451); background-size: 200% 100%; -webkit-background-clip: text;
  background-clip: text; -webkit-text-fill-color: transparent; font-weight: 700;}

/* ---- AI assistant ---- */
.kp-ai {position: relative; display: flex; align-items: center; gap: 1.4rem; padding: 1.2rem 1.4rem; margin: .2rem 0 1.1rem; border-radius: 24px; overflow: hidden;
  border: 1px solid rgba(245,196,81,.40); box-shadow: 0 22px 60px rgba(0,0,0,.5);
  background: radial-gradient(560px 280px at 100% 0%, rgba(245,196,81,.30), transparent 66%), radial-gradient(520px 300px at 0% 100%, rgba(52,211,153,.30), transparent 66%),
    linear-gradient(135deg, #04261a, #0a4a2e 60%, #0d6a3f);}
.kp-orb {position: relative; flex: none; width: 104px; height: 104px;}
.kp-orb i {position: absolute; inset: 0; border-radius: 50%; border: 2px solid rgba(245,196,81,.65); animation: kp-ring 3.2s ease-out infinite;}
.kp-orb i:nth-child(2) {animation-delay: -1.05s;} .kp-orb i:nth-child(3) {animation-delay: -2.1s;}
.kp-orb b {position: absolute; inset: 20px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 2.1rem;
  background: radial-gradient(circle at 32% 28%, #fff7d6, #f5c451 38%, #10b981 90%); box-shadow: 0 0 40px rgba(245,196,81,.6), 0 0 90px rgba(52,211,153,.5) inset;
  animation: kp-glow 3s ease-in-out infinite;}
.kp-ai-name {font-size: 1.7rem; font-weight: 800; letter-spacing: -.02em; line-height: 1.15;
  background: linear-gradient(90deg, #fff, #f5c451); -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent;}
.kp-ai-sub {color: #e6fff0; margin: .25rem 0 .55rem; max-width: 40rem;}
.kp-ai-status {display: inline-flex; align-items: center; gap: .45rem; font-size: .8rem; font-weight: 700; color: #b9f3d4;}
.kp-ai-status::before {content: ""; width: .6rem; height: .6rem; border-radius: 50%; background: #34d399; box-shadow: 0 0 0 0 rgba(52,211,153,.7); animation: kp-ring 2s ease-out infinite;}
.kp-ai-crops {margin-left: auto; display: flex; gap: .4rem; font-size: 2rem;}
.kp-ai-crops span {animation: kp-float 5s ease-in-out infinite; filter: drop-shadow(0 6px 10px rgba(0,0,0,.4));}
.kp-ai-crops span:nth-child(2) {animation-delay: -1.3s;} .kp-ai-crops span:nth-child(3) {animation-delay: -2.6s;} .kp-ai-crops span:nth-child(4) {animation-delay: -3.6s;}

[data-testid="stChatMessage"] {border: 1px solid var(--kp-line); border-radius: 20px; padding: .8rem 1rem; margin: .5rem 0; box-shadow: var(--kp-shadow);
  background: linear-gradient(150deg, rgba(255,255,255,.07), rgba(255,255,255,.02)); backdrop-filter: blur(8px);}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {border-left: 4px solid var(--kp-gold); margin-right: 8%;}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {flex-direction: row-reverse; margin-left: 8%; text-align: right;
  background: linear-gradient(140deg, rgba(52,211,153,.30), rgba(16,185,129,.12)); border-color: rgba(52,211,153,.5);}
[data-testid^="stChatMessageAvatar"] {background: linear-gradient(145deg, #34d399, #f5c451) !important; color: #04150d !important; box-shadow: 0 4px 14px rgba(0,0,0,.4);}
[data-testid="stChatInput"] {border-radius: 999px !important; border: 1px solid rgba(245,196,81,.5) !important; background: rgba(13,31,22,.92) !important;
  box-shadow: 0 0 0 4px rgba(245,196,81,.08), 0 14px 34px rgba(0,0,0,.45);}
[data-testid="stChatInput"] textarea {font-size: 1rem;}

/* ---- round 2 polish ---- */
@keyframes kp-flow {from {background-position: 0 0;} to {background-position: 200% 0;}}
@keyframes kp-beat {from {background-position-x: 0;} to {background-position-x: -320px;}}
.stApp::before {content: ""; position: fixed; top: 0; left: 0; right: 0; height: 3px; z-index: 1000001; pointer-events: none;
  background: linear-gradient(90deg, #34d399, #f5c451, #34d399, #f5c451); background-size: 200% 100%; animation: kp-flow 9s linear infinite;}
:focus-visible {outline: 2px solid var(--kp-gold) !important; outline-offset: 2px;}
[data-testid="stCaptionContainer"] {color: #b4d1c0 !important;}

/* the "pulse": a faint heartbeat line that drifts along the bottom of the hero and the AI header */
.kp-hero::before, .kp-ai::before {content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 64px; pointer-events: none; opacity: .30;
  background: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='320' height='80' viewBox='0 0 320 80'%3E%3Cpath d='M0 42H58L68 42L78 14L90 66L101 30L109 42H200L210 42L219 22L229 58L237 42H320' fill='none' stroke='%23f5c451' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") repeat-x 0 100% / 320px 64px;
  animation: kp-beat 9s linear infinite;}
.kp-ai::before {height: 28px; background-size: 112px 28px; opacity: .26; animation-name: kp-beat-s;}
@keyframes kp-beat-s {from {background-position-x: 0;} to {background-position-x: -112px;}}
.kp-ai > * {position: relative; z-index: 1;}

.kp-scene, .kp-ai, .kp-footer {animation: kp-rise .55s cubic-bezier(.2,.7,.2,1) both;}
[data-testid="stMetric"] {transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; box-shadow: var(--kp-shadow), inset 0 2px 0 rgba(245,196,81,.55);}
[data-testid="stMetric"]:hover {transform: translateY(-3px); border-color: rgba(245,196,81,.55);}
[data-testid="stMetric"] div, [data-testid="stMetric"] {overflow: visible !important; text-overflow: clip !important;}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] div, [data-testid="stMetricValue"] p {white-space: normal !important; overflow-wrap: break-word; line-height: 1.2;}

/* section headings: icon in a small glass chip */
.kp-sec {gap: .75rem !important;}
.kp-sec-ic {display: inline-flex; flex: none; width: 2.2rem; height: 2.2rem; align-items: center; justify-content: center; font-size: 1.15rem; border-radius: 12px;
  background: linear-gradient(145deg, rgba(52,211,153,.22), rgba(245,196,81,.12)); border: 1px solid var(--kp-line); box-shadow: 0 4px 12px rgba(0,0,0,.3);}
.kp-sec span:last-child {font-weight: 800; letter-spacing: -.01em; color: #f7fbf8;}
[data-testid="stPageLink"] a {background: linear-gradient(150deg, rgba(255,255,255,.07), rgba(255,255,255,.02)); border-radius: 999px; padding: .35rem 1rem;
  transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease;}
[data-testid="stPageLink"] a:hover {transform: translateX(4px); border-color: rgba(245,196,81,.6); box-shadow: 0 8px 22px rgba(0,0,0,.35);}
[data-testid="stSidebarNavLink"] {border-radius: 12px;}

/* ---- layout polish: equal-height card rows, balanced charts, tablet stacking ---- */
[data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(> [data-testid="stLayoutWrapper"] > [class*="st-key-kp-card"]),
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [class*="st-key-kp-card"]) {height: 100%;}
[data-testid="stColumn"] [class*="st-key-kp-card"] {height: 100%;}
[data-testid="stColumn"] > [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] > [data-testid="stMetric"]),
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(> [data-testid="stMetric"]),
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] > [data-testid="stMetric"] {height: 100%;}
.kp-card {margin-top: 0;}
[data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"] {margin-bottom: .4rem;}
[data-testid="stCaptionContainer"] {line-height: 1.5;}
[data-testid="stDataFrame"] {margin-bottom: .4rem;}
@media (max-width: 900px) {
  [data-testid="stHorizontalBlock"]:has([class*="st-key-kp-card-price"]) {flex-wrap: wrap;}
  [data-testid="stHorizontalBlock"]:has([class*="st-key-kp-card-price"]) > [data-testid="stColumn"] {min-width: calc(50% - 1rem) !important; flex: 1 1 calc(50% - 1rem) !important;}
  [data-testid="stHorizontalBlock"]:has([data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"]) {flex-wrap: wrap;}
  [data-testid="stHorizontalBlock"]:has([data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"]) > [data-testid="stColumn"] {min-width: 100% !important; flex: 1 1 100% !important;}
}

/* chart boxes: every chart sits in a bordered rounded square card */
[class*="st-key-kp-chartbox"] {border: 1px solid var(--kp-line) !important; border-radius: 16px !important; padding: .9rem .9rem .5rem !important;
  background: linear-gradient(160deg, rgba(255,255,255,.05), rgba(255,255,255,.015)); box-shadow: var(--kp-shadow); margin-bottom: .6rem;}
[class*="st-key-kp-chartbox"] [data-testid="stVegaLiteChart"], [class*="st-key-kp-chartbox"] [data-testid="stArrowVegaLiteChart"] {margin-bottom: 0;}
[class*="st-key-kp-chartbox"]:hover, [class*="st-key-kp-summarybox"]:hover {transform: none;}
[class*="st-key-kp-summarybox"] {border-radius: 16px !important; padding: .6rem 1rem;}
/* fewer symbols: section headings are text only, with the gradient underline */
.kp-sec-ic {display: none !important;}
.kp-sec {gap: 0 !important;}

/* ---- footer ---- */
.kp-footer {position: relative; margin: 2.4rem 0 0; padding: 1.6rem 1rem 1.1rem; text-align: center; border-top: 1px solid var(--kp-line); color: #b9d8c6; font-size: .86rem;}
.kp-footer-crops {font-size: 1.7rem; letter-spacing: .5rem;} .kp-footer b {color: var(--kp-gold);}

@media (max-width: 900px) {
  .kp-ticker {display: none;} .kp-hero-crops {display: none;} .kp-scene {height: 84px;}
  .kp-ai {flex-direction: column; text-align: center;} .kp-ai-crops {margin: 0;}
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {margin-right: 0;}
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {margin-left: 0;}
}
@media (prefers-reduced-motion: reduce) {
  .kp-hero::before, .kp-ai::before, .stApp::before, .kp-scene, .kp-ai, .kp-footer, .kp-hero-crops span, .kp-scene-crops span, .kp-ai-crops span, .kp-orb i, .kp-orb b, .kp-logo, .kp-scene-badge, .kp-ticker-in, .kp-kpi::after,
  .kp-ai-status::before {animation: none !important;}
}
</style>
"""

_TICKER_MR = ("बाजारभाव", "७ दिवसांचा अंदाज", "निव्वळ मिळकतीची तुलना", "English + मराठी", "डेटाबद्दल प्रामाणिक", "विदर्भातील शेतकऱ्यांसाठी")
_TICKER = ("Mandi prices", "7-day estimates", "Net-money comparison", "English + मराठी", "Honest about data", "Built for Vidarbha farmers")


def scene(icon: str = "🌾", label: str = "") -> str:
    """A decorative strip of fields, sun and swaying crops. `icon` is the page's own icon."""
    try:
        from kplib.ui import lang, MR
        words = _TICKER_MR if lang() == MR else _TICKER
    except Exception:
        words = _TICKER
    ticker = "".join(f"{html.escape(t)}<i>✦</i>" for t in words) * 2
    crops = "".join(f"<span>{c}</span>" for c in CROPS)
    return (
        '<div class="kp-scene" aria-hidden="true">'
        '<svg viewBox="0 0 1200 104" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">'
        '<defs><radialGradient id="kpsun" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#fff3c4"/><stop offset=".35" stop-color="#f5c451"/>'
        '<stop offset="1" stop-color="#f5c451" stop-opacity="0"/></radialGradient>'
        '<pattern id="kprows" width="46" height="30" patternUnits="userSpaceOnUse"><path d="M23 30V10M23 17q-8-2-10-9M23 17q8-2 10-9M23 11q-6-2-7-7M23 11q6-2 7-7" '
        'stroke="#f5c451" stroke-width="1.7" fill="none" stroke-linecap="round"/></pattern></defs>'
        '<circle cx="1040" cy="34" r="62" fill="url(#kpsun)"/>'
        '<path d="M0 66C200 28 420 88 640 58S1000 30 1200 62V104H0Z" fill="rgba(16,185,129,.20)"/>'
        '<path d="M0 82C260 52 470 100 720 76S1060 58 1200 82V104H0Z" fill="rgba(16,185,129,.34)"/>'
        '<rect x="0" y="74" width="1200" height="30" fill="url(#kprows)" opacity=".5"/>'
        '<path d="M0 98C300 80 600 106 900 92S1120 90 1200 98V104H0Z" fill="#06110c"/></svg>'
        f'<div class="kp-scene-badge">{html.escape(icon or "🌾")}</div>'
        f'<div class="kp-ticker"><div class="kp-ticker-in">{ticker}</div></div>'
        f'<div class="kp-scene-crops">{crops}</div></div>'
    )


def hero_crops() -> str:
    return '<div class="kp-hero-crops" aria-hidden="true">' + "".join(f"<span>{c}</span>" for c in CROPS) + "</div>"


def ai_orb(name: str, sub: str, status: str) -> str:
    """The AI assistant header: a pulsing golden orb, the name, what it does and a live status."""
    crops = "".join(f"<span>{c}</span>" for c in CROPS)
    return ('<section class="kp-ai" aria-label="' + html.escape(name) + '">'
            '<div class="kp-orb" aria-hidden="true"><i></i><i></i><i></i><b>✨</b></div>'
            f'<div><div class="kp-ai-name">{html.escape(name)}</div><div class="kp-ai-sub">{html.escape(sub)}</div>'
            f'<span class="kp-ai-status">{html.escape(status)}</span></div>'
            f'<div class="kp-ai-crops" aria-hidden="true">{crops}</div></section>')


def footer(line1: str, line2: str) -> str:
    return ('<footer class="kp-footer"><div class="kp-footer-crops" aria-hidden="true">🌾 🌱 🫘 🌿</div>'
            f'<div><b>KrishiPulse</b> · {html.escape(line1)}</div><div>{html.escape(line2)}</div></footer>')
