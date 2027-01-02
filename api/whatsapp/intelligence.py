"""KrishiPulse intelligence service for WhatsApp: turns a farmer's message into a data-backed reply.

Rules (from the brief):
- Every number comes from the KrishiPulse data bundle (Delta tables or the labelled demo CSVs).
  No language model writes prices, forecasts or revenue. Nothing is invented.
- Missing, stale or unavailable data is said plainly.
- Forecasts are labelled as estimates; ranges appear only when back-test errors support them.
- Costs the farmer has not given are "unknown", never zero.
- Replies are short. English and Marathi.

The forecasting and net-revenue maths is NOT written here: it calls kplib (finance, scenarios,
assistant, alerts) and kp_core, the same code the Streamlit pages use.
"""
from __future__ import annotations

import difflib
import re
import time
from datetime import datetime

import pandas as pd
from kplib import alerts as kalerts
from kplib import finance, scenarios
from kplib.assistant import CROP_MR, CROP_WORDS, MANDI_WORDS, Assistant
from kplib.log import log_event

from .config import EN, MR
from .reports import OutFile, Reply, chart_png, report_pdf, slug
from .store import iso

MAX_REPLY = 1500
MAX_REPORT = 2400
CROPS_MR_EXTRA = {"कापसा": "Cotton", "तुरी": "Tur (Arhar)", "हरभऱ्या": "Gram (Chana)", "चना": "Gram (Chana)"}
MANDI_MR = {"Achalpur": "अचलपूर", "Akola": "अकोला", "Amravati": "अमरावती", "Daryapur": "दर्यापूर",
            "Washim": "वाशिम", "Yavatmal": "यवतमाळ"}

KIND_MR = {"below": "खाली", "above": "वर", "move": "बदल"}
MENU_WORDS = {"menu", "help", "hi", "hello", "start", "मदत", "मेनू", "नमस्कार", "हॅलो"}
LANG_WORDS = {"language", "भाषा"}
PROFILE_WORDS = {"profile", "प्रोफाइल"}
ALERT_WORDS = {"alert", "alerts", "सूचना"}
SUMMARY_WORDS = {"summary", "सारांश"}
SET_WORDS = {"crop": "crops", "पीक": "crops", "mandi": "mandis", "बाजार": "mandis", "qty": "quantity",
             "quantity": "quantity", "प्रमाण": "quantity", "district": "district", "जिल्हा": "district"}
SELL_WORDS = ["wait", "waiting", "versus", " vs ", "revenue", "income", "sell today", "थांब", "उत्पन्न", "कमाई",
              "विक्री केल्य", "आज विकू"]
COMPARE_WORDS = ["nearby", "compare mandi", "other mandi", "mandi prices", "इतर बाजार", "जवळच्या", "तुलना"]
EXPLAIN_WORDS = ["explain", "market change", "what changed", "बदल समज", "समजाव"]
PDF_WORDS = ["pdf", "पीडीएफ"]
CHART_WORDS = ["chart", "graph", "diagram", "picture", "photo", "image", "plot", "ग्राफ", "चार्ट", "आलेख", "फोटो", "चित्र"]
REPORT_WORDS = ["report", "all information", "all info", "full info", "everything", "सर्व माहिती", "पूर्ण माहिती", "अहवाल"]


def _t(lang, en, mr):
    return mr if lang == MR else en


def _inr(x):
    return f"₹{x:,.0f}"


def _find(q, table):
    # longest keyword first so "tur" cannot win over a more specific word
    for w in sorted(table, key=len, reverse=True):
        if w in q:
            return table[w]
    return None


def _crop(q):
    return _find(q, {**CROP_WORDS, **CROPS_MR_EXTRA})


def _mandi(q):
    return _find(q, MANDI_WORDS)


def _fuzzy(q, table):
    """Spelling slips: "cotten" finds cotton, "akolla" finds Akola. Only English words of 4+ letters, close matches only."""
    keys = [k for k in table if k.isascii() and len(k) >= 4]
    for w in re.findall(r"[a-z]{4,}", q):
        m = difflib.get_close_matches(w, keys, n=1, cutoff=0.8)
        if m:
            return table[m[0]]
    return None


NOT_PLACES = {"my", "the", "this", "that", "last", "next", "india", "maharashtra", "today", "week", "market", "mandi",
              "kharif", "rabi", "year", "month", "general", "total", "all", "each", "price", "rate"}


def _unknown_place(q, crop_words, mandi_words):
    """A place the farmer named ("in nagpur") that is not one of our mandis, or None."""
    m = re.search(r"\b(?:in|at|near)\s+([a-z]{3,})\b", q)
    if not m or m.group(1) in NOT_PLACES:
        return None
    w = m.group(1)
    if _find(w, mandi_words) or _fuzzy(w, mandi_words) or _find(w, crop_words) or _fuzzy(w, crop_words):
        return None
    return w.title()


def _name_crop(c, lang):
    return CROP_MR.get(c, c) if lang == MR else c


def _name_mandi(m, lang):
    return MANDI_MR.get(m, m) if lang == MR else m


class IntelligenceService:
    """`respond(farmer, text, lang, now)` is the function the Processor calls for every question."""

    def __init__(self, store, bundle_loader=None, ttl_s=600, clock=time.monotonic, llm=None):
        self.llm = llm   # optional: answers general farming questions the rules below do not cover
        self._ctx = {}   # farmer id -> last crop / mandi they named, so "Cotton" after "Which crop?" finishes the question
        if bundle_loader is None:
            from kplib.data import load_bundle as bundle_loader
        self.store, self._load, self._ttl, self._clock = store, bundle_loader, ttl_s, clock
        self._bundle, self._loaded_at, self._fc_cache = None, None, {}

    # ---- data ---------------------------------------------------------
    def bundle(self):
        """Cached data bundle. A WhatsApp message never triggers a fresh Spark/SQL job unless the cache expired."""
        now = self._clock()
        if self._bundle is None or now - self._loaded_at > self._ttl:
            self._bundle, self._loaded_at, self._fc_cache = self._load(), now, {}
        return self._bundle

    def _source_lines(self, b, lang, date):
        label = b.source_label
        lines = [_t(lang, f"Source: {label}, data as of {date}", f"स्रोत: {label}, माहिती {date} पर्यंतची")]
        if b.synthetic:
            lines.append(_t(lang, "⚠️ Demo data (synthetic) - not real mandi prices.",
                            "⚠️ डेमो माहिती (कृत्रिम) - खरे बाजारभाव नाहीत."))
        return lines

    def _series(self, b, crop, mandi):
        p = b.prices
        d = p[(p["commodity"] == crop) & (p["market"] == mandi)]
        return d.groupby("date")["modal_price"].mean().sort_index()

    def _forecasts(self, b, crop, mandi, series):
        key = (crop, mandi, str(series.index[-1]) if len(series) else "")
        if key not in self._fc_cache:
            self._fc_cache[key] = scenarios.forecast_points(series)
        return self._fc_cache[key]

    # ---- entry point --------------------------------------------------
    def respond(self, farmer: dict, text: str, lang: str, now: datetime) -> str:
        try:
            body = self._respond(farmer, text, lang, now)
        except Exception as e:  # never leave a farmer without an honest answer
            log_event("intelligence error", level=40, error=type(e).__name__)
            body = _t(lang, "Sorry, I could not look that up right now. Please try again in a little while.",
                      "क्षमा करा, सध्या ही माहिती शोधता आली नाही. थोड्या वेळाने पुन्हा प्रयत्न करा.")
        files = getattr(body, "files", ())
        text = str(body)[:(getattr(body, "limit", 0) or MAX_REPLY)]
        return Reply(text, files) if files else text

    def _respond(self, farmer, text, lang, now):
        q = " ".join((text or "").lower().split())
        first_time = not farmer.get("consent_at")
        if first_time:
            self.store.update_farmer(farmer["id"], consent_at=iso(now))
            farmer = self.store.get_farmer(farmer["id"])
        welcome = self._welcome(lang) if first_time else ""
        if q in MENU_WORDS:
            return welcome or self._menu(lang)
        out = self._command(farmer, q, lang, now)
        if out is None:
            out = self._question(farmer, q, lang)
        if not welcome:
            return out
        joined = f"{welcome}\n\n{out}"
        return Reply(joined, out.files, getattr(out, "limit", 0)) if getattr(out, "files", ()) else joined

    # ---- commands -----------------------------------------------------
    def _welcome(self, lang):
        return _t(lang,
                  "🌱 Welcome to KrishiPulse. I answer from mandi price data. Your messages are used only to reply "
                  "to you. Send STOP any time to unsubscribe.\n\n" + self._menu(lang),
                  "🌱 KrishiPulse मध्ये स्वागत. मी बाजारभावाच्या माहितीवरून उत्तर देतो. तुमचे संदेश फक्त उत्तरासाठी वापरले "
                  "जातात. कधीही थांबण्यासाठी STOP पाठवा.\n\n" + self._menu(lang))

    def _menu(self, lang):
        return _t(lang,
                  "Ask, for example:\n• cotton price in Achalpur\n• best mandi for soybean\n• cotton forecast Akola\n"
                  "• sell today or wait cotton Akola\n• cotton price chart Akola (a picture)\n• cotton pdf (a PDF report)\n"
                  "• full report cotton Akola\n\nCommands: MENU, HELP, LANGUAGE, PROFILE, ALERTS, STOP\n"
                  "Set up: CROP cotton, MANDI akola, QTY 10",
                  "उदाहरणार्थ विचारा:\n• अचलपूर कापूस भाव\n• सोयाबीनसाठी सर्वोत्तम बाजार\n• अकोला कापूस अंदाज\n"
                  "• कापूस अकोला आज विकू की थांबू\n• अकोला कापूस भाव चार्ट (चित्र)\n• कापूस pdf (PDF अहवाल)\n"
                  "• कापूस अकोला पूर्ण माहिती\n\nआदेश: MENU, HELP, LANGUAGE, PROFILE, ALERTS, STOP\n"
                  "सेटअप: पीक कापूस, बाजार अकोला, प्रमाण 10")

    def _command(self, farmer, q, lang, now):
        parts = q.split()
        if not parts:
            return None
        head, args = parts[0], parts[1:]
        fid = farmer["id"]
        if head in LANG_WORDS:
            want = None
            if args:
                a = args[0]
                want = MR if a in ("marathi", "मराठी", "mr") else EN if a in ("english", "इंग्रजी", "en") else None
            new = want or (EN if farmer["language"] == MR else MR)
            self.store.update_farmer(fid, language=new)
            return _t(new, "Language set to English.", "भाषा मराठी केली आहे.")
        if head in PROFILE_WORDS:
            return self._profile_text(self.store.get_farmer(fid), lang)
        if head in SET_WORDS and args:
            out = self._set_profile(farmer, SET_WORDS[head], " ".join(args), lang)
            if out is not None:
                return out
        if head in SUMMARY_WORDS and args:
            on = args[0] in ("on", "yes", "चालू")
            self.store.update_farmer(fid, daily_summary=int(on))
            return _t(lang, "Daily summary is ON. It is sent only when a message can be sent without extra cost."
                      if on else "Daily summary is OFF.",
                      "दैनिक सारांश चालू केला आहे. अतिरिक्त खर्च न होता पाठवता येईल तेव्हाच तो पाठवला जाईल."
                      if on else "दैनिक सारांश बंद केला आहे.")
        if head in ALERT_WORDS:
            return self._alerts(farmer, args, lang, now)
        return None

    def _profile_text(self, f, lang):
        crops = ", ".join(_name_crop(c, lang) for c in f["crops"]) or "-"
        mandis = ", ".join(_name_mandi(m, lang) for m in f["mandis"]) or "-"
        qty = f"{f['quantity']:g}" if f["quantity"] else "-"
        return _t(lang, f"Your profile\nLanguage: English\nDistrict: {f['district'] or '-'}\nCrops: {crops}\n"
                  f"Mandis: {mandis}\nQuantity (quintals): {qty}\nChange: CROP cotton, MANDI akola, QTY 10",
                  f"तुमचे प्रोफाइल\nभाषा: मराठी\nजिल्हा: {f['district'] or '-'}\nपिके: {crops}\nबाजार: {mandis}\n"
                  f"प्रमाण (क्विंटल): {qty}\nबदलण्यासाठी: पीक कापूस, बाजार अकोला, प्रमाण 10")

    def _set_profile(self, farmer, field, value, lang):
        b = self.bundle()
        fid = farmer["id"]
        if field == "quantity":
            m = re.search(r"\d+(\.\d+)?", value)
            qty = float(m.group()) if m else 0
            if not 0 < qty <= 100000:
                return _t(lang, "Please send a quantity in quintals, for example: QTY 10.",
                          "कृपया क्विंटलमध्ये प्रमाण पाठवा, उदा: प्रमाण 10.")
            self.store.update_farmer(fid, quantity=qty)
            return _t(lang, f"Quantity saved: {qty:g} quintals.", f"प्रमाण जतन केले: {qty:g} क्विंटल.")
        if field == "district":
            self.store.update_farmer(fid, district=re.sub(r"[^\w\u0900-\u097F ]", "", value)[:40])
            return _t(lang, "District saved.", "जिल्हा जतन केला.")
        canon = _crop(value) if field == "crops" else _mandi(value)
        known = b.crops if field == "crops" else b.markets
        if canon not in known:
            if len(value.split()) > 2:
                return None  # a longer sentence that merely starts with "mandi"/"crop": treat it as a question
            return _t(lang, "I do not have data for that. Available: " + ", ".join(known),
                      "त्यासाठी माझ्याकडे माहिती नाही. उपलब्ध: " + ", ".join(
                          (_name_crop if field == "crops" else _name_mandi)(k, MR) for k in known))
        cur = list(farmer[field])
        if canon not in cur:
            cur.append(canon)
        self.store.update_farmer(fid, **{field: cur[:5]})
        name = (_name_crop if field == "crops" else _name_mandi)(canon, lang)
        return _t(lang, f"Saved: {name}.", f"जतन केले: {name}.")

    def _alerts(self, farmer, args, lang, now):
        fid = farmer["id"]
        if not args:
            rules = self.store.list_rules(fid)
            if not rules:
                return _t(lang, "You have no alerts. Example: ALERT cotton akola below 6000",
                          "तुमच्याकडे कोणतीही सूचना नाही. उदा: सूचना कापूस अकोला खाली 6000")
            lines = [f"{r['id']}. {_name_crop(r['crop'], lang)}, {_name_mandi(r['market'], lang)}: "
                     f"{r['kind']} {r['threshold']:g}" for r in rules]
            return _t(lang, "Your alerts:\n", "तुमच्या सूचना:\n") + "\n".join(lines) + _t(
                lang, "\nTurn off: ALERT OFF", "\nबंद करण्यासाठी: सूचना बंद")
        if args[0] in ("off", "stop", "बंद"):
            n = self.store.deactivate_rules(fid)
            return _t(lang, f"{n} alert(s) turned off.", f"{n} सूचना बंद केल्या.")
        joined = " ".join(args)
        crop, mandi = _crop(joined), _mandi(joined)
        m = re.search(r"(\d+(\.\d+)?)", joined)
        kind = ("below" if re.search(r"below|under|खाली|कमी", joined) else
                "above" if re.search(r"above|over|वर|जास्त", joined) else
                "move" if re.search(r"move|change|बदल", joined) else None)
        b = self.bundle()
        if not (crop and mandi and kind and m) or crop not in b.crops or mandi not in b.markets:
            return _t(lang, "Format: ALERT cotton akola below 6000 (or above / move 5).",
                      "पद्धत: सूचना कापूस अकोला खाली 6000 (किंवा वर / बदल 5).")
        try:
            kalerts.Rule(kind, crop, mandi, float(m.group(1)))
        except ValueError as e:
            return _t(lang, f"That alert is not valid: {e}", "ही सूचना योग्य नाही.")
        if len(self.store.list_rules(fid)) >= 10:
            return _t(lang, "You can have at most 10 alerts. Send ALERT OFF first.",
                      "जास्तीत जास्त 10 सूचना ठेवता येतात. आधी सूचना बंद पाठवा.")
        self.store.add_rule(fid, kind, crop, mandi, float(m.group(1)), now)
        return _t(lang, f"Alert saved: {crop}, {mandi}, {kind} {float(m.group(1)):g}. "
                  "You get at most a few alerts per day, only when a message can be sent without extra cost.",
                  f"सूचना जतन केली: {_name_crop(crop, lang)}, {_name_mandi(mandi, lang)}, {KIND_MR[kind]} "
                  f"{float(m.group(1)):g}. दिवसाला मोजक्याच सूचना, अतिरिक्त खर्चाशिवाय पाठवता येईल तेव्हाच.")

    # ---- questions ----------------------------------------------------
    def _question(self, farmer, q, lang):
        b = self.bundle()
        crop_words = {**CROP_WORDS, **CROPS_MR_EXTRA}
        crop_q = _crop(q) or _fuzzy(q, crop_words)
        mandi_q = _mandi(q) or _fuzzy(q, MANDI_WORDS)
        ctx = self._recall(farmer)
        self._remember(farmer, crop_q, mandi_q)
        crop = crop_q or ctx.get("crop") or (farmer["crops"][0] if farmer["crops"] else None)
        mandi = mandi_q or ctx.get("mandi") or (farmer["mandis"][0] if farmer["mandis"] else None)
        place = None if mandi_q else _unknown_place(q, crop_words, MANDI_WORDS)
        if place:
            names = ", ".join(_name_mandi(m, lang) for m in sorted(set(MANDI_WORDS.values())))
            return _t(lang, f"I do not have price data for {place}. Mandis I have: {names}. "
                            f"Try: {_name_crop(crop, lang) if crop else 'cotton'} price akola",
                      f"{place} साठी भावाची माहिती माझ्याकडे नाही. उपलब्ध बाजार: {names}. "
                      f"असे विचारा: अकोला कापूस भाव")
        if any(w in q for w in PDF_WORDS):
            return self._file_reply(b, "pdf", crop, mandi, lang)
        if any(w in q for w in CHART_WORDS):
            return self._file_reply(b, "chart", crop, mandi, lang)
        if any(w in q for w in REPORT_WORDS):
            return self._full_text(b, crop, mandi, lang)
        if any(w in f" {q} " for w in SELL_WORDS):
            return self._sell(b, farmer, q, crop, mandi, lang)
        if any(w in q for w in COMPARE_WORDS):
            return self._compare(b, crop, lang)
        a_lang = MR if lang == MR else "English"
        assistant = Assistant(b)
        if any(w in q for w in EXPLAIN_WORDS):
            return self._explain(b, farmer, crop, mandi, lang)
        if any(w in q for w in ("best", "highest", "सर्वोत्तम", "जास्त भाव", "कोणत्या बाजार", "कुठे विक")):
            return self._with_sources(assistant.answer(q, a_lang, self._prof(farmer)), b, lang)
        if any(w in q for w in ("arrival", "आवक")):
            return self._with_sources(assistant.answer(q, a_lang, self._prof(farmer)), b, lang)
        if any(w in q for w in ("forecast", "predict", "next 7", "next 14", "expected", "अंदाज", "पुढील")):
            return self._forecast(b, crop, mandi, lang)
        if any(w in q for w in ("week", "changed", "आठवड", "बदल")):
            return self._with_sources(assistant.answer(q, a_lang, self._prof(farmer)), b, lang)
        if any(w in q for w in ("price", "rate", "भाव", "किंमत", "दर", "bhav")):
            return self._price(b, crop, mandi, lang)  # asks for the crop or mandi if either is missing
        if crop and mandi:
            return self._price(b, crop, mandi, lang)
        if crop_q:                   # just a crop name and no mandi known: show that crop across the mandis
            return self._compare(b, crop_q, lang)
        if mandi_q:
            return self._need(None, mandi_q, lang)
        general = self.llm.answer_text(q, lang) if (self.llm is not None and q) else None
        if general:
            return general
        return _t(lang, "I could not match that to a crop or a mandi. I can help with prices, forecasts and sell-or-wait advice. "
                        "Try:\n• cotton price akola\n• best mandi for soybean\n• cotton forecast akola\nSend MENU for everything.",
                  "हे मला पीक किंवा बाजाराशी जोडता आले नाही. मी भाव, अंदाज आणि विकायचे की थांबायचे यात मदत करू शकतो. "
                  "असे विचारा:\n• अकोला कापूस भाव\n• सोयाबीनसाठी सर्वोत्तम बाजार\n• अकोला कापूस अंदाज\nसर्व पर्यायांसाठी MENU पाठवा.")

    def _recall(self, farmer, ttl_s=1800):
        c = self._ctx.get(farmer["id"])
        return c if c and time.monotonic() - c["t"] < ttl_s else {}

    def _remember(self, farmer, crop, mandi):
        if crop or mandi:
            old = self._recall(farmer)
            self._ctx[farmer["id"]] = {"crop": crop or old.get("crop"), "mandi": mandi or old.get("mandi"), "t": time.monotonic()}
            if len(self._ctx) > 500:   # bounded memory
                self._ctx.pop(next(iter(self._ctx)))

    @staticmethod
    def _prof(farmer):
        return {"crops": farmer["crops"], "mandis": farmer["mandis"]}

    def _with_sources(self, a, b, lang):
        text = a.text
        if a.status == "ok" and a.sources:
            text += "\n" + "\n".join(a.sources)
            if b.synthetic:
                text += "\n" + self._source_lines(b, lang, "")[-1]
        return text

    def _need(self, crop, mandi, lang, need_mandi=True):
        if not crop:
            return _t(lang, "Which crop? For example: cotton, soybean, tur, gram.",
                      "कोणते पीक? उदा: कापूस, सोयाबीन, तूर, हरभरा.")
        if need_mandi and not mandi:
            return _t(lang, "Which mandi? For example: Achalpur, Akola, Amravati.",
                      "कोणता बाजार? उदा: अचलपूर, अकोला, अमरावती.")
        return None

    def _price(self, b, crop, mandi, lang):
        n = self._need(crop, mandi, lang)
        if n:
            return n
        q = finance.latest_quotes(b.prices, crop)
        row = q[q["market"] == mandi]
        if row.empty:
            return _t(lang, f"I do not have price data for {crop} at {mandi}.",
                      f"{_name_mandi(mandi, MR)} येथील {_name_crop(crop, MR)} चा भाव माझ्याकडे नाही.")
        r = row.iloc[0]
        d = pd.to_datetime(r["date"]).date().isoformat()
        stale = (pd.to_datetime(q["date"]).max() - pd.to_datetime(r["date"])).days
        lo, hi = r.get("min_price"), r.get("max_price")
        rng = (_t(lang, f"Min-Max: {_inr(lo)} - {_inr(hi)}", f"किमान-कमाल: {_inr(lo)} - {_inr(hi)}")
               if pd.notna(lo) and pd.notna(hi) else _t(lang, "Min-Max: not available", "किमान-कमाल: उपलब्ध नाही"))
        lines = [f"🌱 {_name_mandi(mandi, lang)} - {_name_crop(crop, lang)}",
                 _t(lang, f"Modal price: {_inr(r['modal_price'])} per quintal",
                    f"सर्वसाधारण भाव: {_inr(r['modal_price'])} प्रति क्विंटल"), rng,
                 _t(lang, f"Price date: {d}", f"भावाची तारीख: {d}")]
        if stale >= 7:
            lines.append(_t(lang, f"⚠️ This price is {stale} days older than the newest price of other mandis.",
                            f"⚠️ हा भाव इतर बाजारांच्या ताज्या भावापेक्षा {stale} दिवस जुना आहे."))
        lines += self._source_lines(b, lang, d)
        lines.append(_t(lang, "Reply COMPARE to see other mandis.", "इतर बाजार पाहण्यासाठी तुलना पाठवा."))
        return "\n".join(lines)

    def _compare(self, b, crop, lang):
        n = self._need(crop, None, lang, need_mandi=False)
        if n:
            return n
        q = finance.latest_quotes(b.prices, crop).sort_values("modal_price", ascending=False)
        if q.empty:
            return _t(lang, f"I do not have price data for {crop}.", f"{_name_crop(crop, MR)} चा भाव माझ्याकडे नाही.")
        d = pd.to_datetime(q["date"]).max().date().isoformat()
        lines = [_t(lang, f"🌱 {crop}: mandi prices per quintal", f"🌱 {_name_crop(crop, lang)}: बाजारभाव प्रति क्विंटल")]
        top = q["modal_price"].iloc[0]
        for r in q.head(6).itertuples():
            diff = "" if r.modal_price == top else f" ({r.modal_price - top:+,.0f})"
            lines.append(f"• {_name_mandi(r.market, lang)}: {_inr(r.modal_price)}{diff}")
        lines.append(_t(lang, "Transport and other costs are not included. Send TRANSPORT costs with a sell question "
                        "to see net money.",
                        "वाहतूक व इतर खर्च धरलेला नाही. निव्वळ रक्कम पाहण्यासाठी विक्रीच्या प्रश्नासोबत वाहतूक खर्च पाठवा."))
        lines += self._source_lines(b, lang, d)
        return "\n".join(lines)

    def _forecast(self, b, crop, mandi, lang):
        n = self._need(crop, mandi, lang)
        if n:
            return n
        s = self._series(b, crop, mandi)
        if s.empty:
            return _t(lang, f"I do not have price data for {crop} at {mandi}.",
                      f"{_name_mandi(mandi, MR)} येथील {_name_crop(crop, MR)} चा भाव माझ्याकडे नाही.")
        d = s.index[-1].date().isoformat()
        fc = self._forecasts(b, crop, mandi, s)
        head = f"🌱 {_name_mandi(mandi, lang)} - {_name_crop(crop, lang)}"
        if fc["status"] != "ok":
            return "\n".join([head, _t(lang,
                              f"Not enough price history for a reliable forecast ({fc['n_points']} days, need "
                              f"{scenarios.MIN_HISTORY}). I will not guess.",
                              f"विश्वसनीय अंदाजासाठी पुरेशी भावाची माहिती नाही ({fc['n_points']} दिवस, "
                              f"{scenarios.MIN_HISTORY} हवे). मी अंदाजे सांगणार नाही.")])
        lines = [head, _t(lang, "Forecast (an estimate, NOT an actual price):", "अंदाज (खरा भाव नाही, फक्त अंदाज):"),
                 _t(lang, f"Latest actual price: {_inr(s.iloc[-1])} ({d})", f"ताजा प्रत्यक्ष भाव: {_inr(s.iloc[-1])} ({d})")]
        for h in (7, 14):
            p = fc["points"].get(h)
            if not p:
                lines.append(_t(lang, f"{h} days: not available", f"{h} दिवस: उपलब्ध नाही"))
                continue
            rng = (_t(lang, f", likely range {_inr(p['lo'])} - {_inr(p['hi'])}", f", शक्य श्रेणी {_inr(p['lo'])} - {_inr(p['hi'])}")
                   if p["lo"] is not None else _t(lang, " (range not shown: too few past tests)", " (श्रेणी नाही: पुरेशा मागील चाचण्या नाहीत)"))
            lines.append(_t(lang, f"In {h} days: {_inr(p['yhat'])}{rng}", f"{h} दिवसांनी: {_inr(p['yhat'])}{rng}"))
        p7 = fc["points"].get(7)
        if p7:
            lines.append(_t(lang, f"Model: {p7['model']}; typical error ₹{p7['mae']:.0f} per quintal in past tests.",
                            f"मॉडेल: {p7['model']}; मागील चाचण्यांत सरासरी चूक ₹{p7['mae']:.0f} प्रति क्विंटल."))
            if p7["beats_naive"] is False:
                lines.append(_t(lang, "Note: in past tests this model did not beat the simple 'price stays the same' guess.",
                                "टीप: मागील चाचण्यांत हे मॉडेल 'भाव तसाच राहील' या साध्या अंदाजापेक्षा चांगले ठरले नाही."))
        lines += self._source_lines(b, lang, d)
        return "\n".join(lines)

    # ---- pictures, PDFs and the full summary ---------------------------
    def _p7(self, b, crop, mandi):
        """The 7-day estimate for the picture or PDF (None when there is not enough history: nothing is guessed)."""
        if not (crop and mandi):
            return None
        s = self._series(b, crop, mandi)
        if s.empty:
            return None
        fc = self._forecasts(b, crop, mandi, s)
        return fc["points"].get(7) if fc["status"] == "ok" else None

    def _file_reply(self, b, kind, crop, mandi, lang):
        n = self._need(crop, None, lang, need_mandi=False)
        if n:
            return n
        q = finance.latest_quotes(b.prices, crop)
        if q.empty:
            return _t(lang, f"I do not have price data for {crop}.", f"{_name_crop(crop, MR)} चा भाव माझ्याकडे नाही.")
        if mandi and q[q["market"] == mandi].empty:
            mandi = None
        d = pd.to_datetime(q["date"]).max().date().isoformat()
        p7 = self._p7(b, crop, mandi)
        where = _name_mandi(mandi, lang) if mandi else _t(lang, "all mandis", "सर्व बाजार")
        try:
            if kind == "pdf":
                data = report_pdf(b, crop, mandi, p7)
                f = OutFile(f"krishipulse-{slug(crop, mandi)}-report.pdf", "application/pdf", data)
            else:
                data = chart_png(b, crop, mandi, 30, p7)
                f = OutFile(f"krishipulse-{slug(crop, mandi)}-chart.png", "image/png", data)
        except Exception as e:  # no matplotlib, or a drawing problem: say so and still give the numbers
            log_event("report render failed", level=40, error=type(e).__name__, kind=kind)
            fallback = self._price(b, crop, mandi, lang) if mandi else self._compare(b, crop, lang)
            return fallback + "\n" + _t(lang, "⚠️ I could not make the picture or PDF right now, so here are the numbers.",
                                        "⚠️ सध्या चित्र किंवा PDF तयार करता आले नाही, म्हणून आकडे देत आहे.")
        if kind == "pdf":
            head = _t(lang, f"📄 KrishiPulse report: {_name_crop(crop, lang)} - {where}. The PDF is in English.",
                      f"📄 KrishiPulse अहवाल: {_name_crop(crop, lang)} - {where}. PDF इंग्रजीत आहे.")
        else:
            head = _t(lang, f"📈 {_name_crop(crop, lang)} - {where}: modal price, last 30 days.",
                      f"📈 {_name_crop(crop, lang)} - {where}: सर्वसाधारण भाव, गेले ३० दिवस.")
        if mandi:
            sr = self._series(b, crop, mandi)
            head += "\n" + _t(lang, f"Latest: {_inr(sr.iloc[-1])} per quintal ({sr.index[-1].date().isoformat()}).",
                              f"ताजा भाव: {_inr(sr.iloc[-1])} प्रति क्विंटल ({sr.index[-1].date().isoformat()}).")
        text = head + "\n" + "\n".join(self._source_lines(b, lang, d))
        return Reply(text, [f])

    def _full_text(self, b, crop, mandi, lang):
        """Everything KrishiPulse knows about one crop, in one message. Every number is from the data bundle."""
        n = self._need(crop, None, lang, need_mandi=False)
        if n:
            return n
        q = finance.latest_quotes(b.prices, crop).sort_values("modal_price", ascending=False)
        if q.empty:
            return _t(lang, f"I do not have price data for {crop}.", f"{_name_crop(crop, MR)} चा भाव माझ्याकडे नाही.")
        d = pd.to_datetime(q["date"]).max().date().isoformat()
        lines = [_t(lang, f"🌱 KrishiPulse - {_name_crop(crop, lang)}: full report", f"🌱 KrishiPulse - {_name_crop(crop, lang)}: पूर्ण माहिती")]
        row = q[q["market"] == mandi] if mandi else q.iloc[0:0]
        if not row.empty:
            r = row.iloc[0]
            lines.append(_t(lang, f"\n📍 {_name_mandi(mandi, lang)} today", f"\n📍 {_name_mandi(mandi, lang)} आज"))
            lines.append(_t(lang, f"Modal price: {_inr(r['modal_price'])} per quintal", f"सर्वसाधारण भाव: {_inr(r['modal_price'])} प्रति क्विंटल"))
            if pd.notna(r.get("min_price")) and pd.notna(r.get("max_price")):
                lines.append(_t(lang, f"Min-Max: {_inr(r['min_price'])} - {_inr(r['max_price'])}", f"किमान-कमाल: {_inr(r['min_price'])} - {_inr(r['max_price'])}"))
            p7 = self._p7(b, crop, mandi)
            if p7:
                rng = (f" ({_inr(p7['lo'])} - {_inr(p7['hi'])})" if p7["lo"] is not None else "")
                lines.append(_t(lang, f"7-day estimate: {_inr(p7['yhat'])}{rng} - an estimate, not a price",
                                f"७ दिवसांचा अंदाज: {_inr(p7['yhat'])}{rng} - अंदाज आहे, भाव नाही"))
            else:
                lines.append(_t(lang, "7-day estimate: not enough history, so I will not guess", "७ दिवसांचा अंदाज: पुरेशी माहिती नाही, म्हणून अंदाज देत नाही"))
        top = q.iloc[0]
        lines.append(_t(lang, f"\n🏆 Best price today: {_name_mandi(top['market'], lang)} {_inr(top['modal_price'])}",
                        f"\n🏆 आजचा सर्वोत्तम भाव: {_name_mandi(top['market'], lang)} {_inr(top['modal_price'])}"))
        lines.append(_t(lang, "All mandis (per quintal):", "सर्व बाजार (प्रति क्विंटल):"))
        lines += [f"• {_name_mandi(r.market, lang)}: {_inr(r.modal_price)}" for r in q.itertuples()]
        lines.append(_t(lang, "\nCosts (transport etc.) are not included.", "\nवाहतूक इ. खर्च धरलेला नाही."))
        lines += self._source_lines(b, lang, d)
        lines.append(_t(lang, f"For a picture send: {crop.split()[0].lower()} price chart. For a PDF send: {crop.split()[0].lower()} pdf",
                        "चित्रासाठी पाठवा: कापूस भाव चार्ट. PDF साठी: कापूस pdf"))
        return Reply("\n".join(lines), limit=MAX_REPORT)

    def _sell(self, b, farmer, q, crop, mandi, lang):
        n = self._need(crop, mandi, lang)
        if n:
            return n
        qty = farmer.get("quantity")
        if not qty:
            return _t(lang, "How many quintals do you have? Send for example: QTY 10, then ask again.",
                      "तुमच्याकडे किती क्विंटल आहे? उदा. पाठवा: प्रमाण 10, मग पुन्हा विचारा.")
        s = self._series(b, crop, mandi)
        if s.empty:
            return _t(lang, f"I do not have price data for {crop} at {mandi}.",
                      f"{_name_mandi(mandi, MR)} येथील {_name_crop(crop, MR)} चा भाव माझ्याकडे नाही.")
        fc = self._forecasts(b, crop, mandi, s)
        tr = re.search(r"(?:transport|वाहतूक)\D{0,6}(\d+(?:\.\d+)?)", q)
        pct = re.search(r"(\d{1,3})\s*%", q)
        exp = scenarios.Expenses(transport_per_quintal=float(tr.group(1)) if tr else None)
        split = min(int(pct.group(1)), 100) if pct else 50
        df = scenarios.build_scenarios(float(qty), float(s.iloc[-1]), fc, exp, sell_pct_today=split)
        d = s.index[-1].date().isoformat()
        value = "net_known" if tr else "gross"
        lines = [f"🌱 {_name_mandi(mandi, lang)} - {_name_crop(crop, lang)}, {qty:g} " + _t(lang, "quintals", "क्विंटल"),
                 _t(lang, "What you could get (estimates, not a guarantee):" if not tr else
                    "Money after the transport cost you gave (estimates):",
                    "तुम्हाला काय मिळू शकते (अंदाज, हमी नाही):" if not tr else "तुम्ही दिलेला वाहतूक खर्च वजा केल्यावर (अंदाज):")]
        labels = {"today": _t(lang, "Sell all today", "आज सर्व विका"),
                  "h7": _t(lang, "Sell all after 7 days", "7 दिवसांनी सर्व विका"),
                  "h14": _t(lang, "Sell all after 14 days", "14 दिवसांनी सर्व विका"),
                  "split": _t(lang, f"{split}% today, rest after 7 days", f"{split}% आज, उरलेले 7 दिवसांनी")}
        for r in df.itertuples():
            if r.status != "ok":
                lines.append(f"• {labels[r.key]}: " + _t(lang, "forecast not available", "अंदाज उपलब्ध नाही"))
                continue
            rng = ""
            lo, hi = (r.net_low, r.net_high) if tr else (r.gross_low, r.gross_high)
            if lo is not None and hi is not None and not pd.isna(lo) and r.key != "today":
                rng = _t(lang, f" (range {_inr(lo)} - {_inr(hi)})", f" (श्रेणी {_inr(lo)} - {_inr(hi)})")
            lines.append(f"• {labels[r.key]}: {_inr(getattr(r, value))}{rng}")
        lines.append(_t(lang, "Costs not given are unknown and NOT deducted." if not tr else
                        "Other costs are unknown and NOT deducted.",
                        "न दिलेला खर्च माहीत नाही आणि वजा केलेला नाही." if not tr else "इतर खर्च माहीत नाही आणि वजा केलेला नाही."))
        if not tr:
            lines.append(_t(lang, "Add costs: e.g. 'sell today or wait cotton akola transport 120' (per quintal).",
                            "खर्च जोडा: उदा. 'कापूस अकोला विकू की थांबू वाहतूक 120' (प्रति क्विंटल)."))
        lines.append(_t(lang, "This is information, not advice to buy or sell. Future prices can differ.",
                        "ही फक्त माहिती आहे, खरेदी-विक्रीचा सल्ला नाही. पुढचे भाव वेगळे असू शकतात."))
        lines += self._source_lines(b, lang, d)
        return "\n".join(lines)

    def _explain(self, b, farmer, crop, mandi, lang):
        adv = b.advisories
        d = adv
        if farmer["crops"]:
            d = d[d["commodity"].isin(farmer["crops"])]
        if crop:
            d = adv[adv["commodity"] == crop]
        if mandi:
            d = d[d["market"] == mandi]
        if d.empty:
            return _t(lang, "I do not have data for that selection.", "त्या निवडीसाठी माझ्याकडे माहिती नाही.")
        day = str(d["last_date"].max())[:10]
        top = d.reindex(d["change_pct"].abs().sort_values(ascending=False).index).head(3)
        lines = [_t(lang, "Biggest estimated moves in the next 7 days (estimates):",
                    "पुढील 7 दिवसांतील सर्वात मोठे अंदाजित बदल (अंदाज):")]
        for r in top.itertuples():
            lines.append(f"• {_name_crop(r.commodity, lang)}, {_name_mandi(r.market, lang)}: {_inr(r.last_price)} → "
                         f"{r.change_pct:+.1f}%")
        lines.append(_t(lang, "I only report the numbers; I cannot tell you why prices move.",
                        "मी फक्त आकडे सांगतो; भाव का बदलतात ते मी सांगू शकत नाही."))
        lines += self._source_lines(b, lang, day)
        return "\n".join(lines)
