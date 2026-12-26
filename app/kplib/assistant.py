"""Market-information assistant (P9). Tool-based: every number comes from KrishiPulse data.

No language model writes prices or forecasts here. Questions are routed to small data tools;
if the data is missing the assistant says so. Text only (voice is not implemented).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from . import finance
from .arrivals import has_arrivals, weekly_arrivals

MR = "मराठी"
CROP_WORDS = {"cotton": "Cotton", "कापूस": "Cotton", "कापसाचा": "Cotton", "कापसाला": "Cotton",
              "soybean": "Soyabean", "soyabean": "Soyabean", "सोयाबीन": "Soyabean",
              "tur": "Tur (Arhar)", "arhar": "Tur (Arhar)", "तूर": "Tur (Arhar)",
              "gram": "Gram (Chana)", "chana": "Gram (Chana)", "हरभरा": "Gram (Chana)", "हरभऱ्याचा": "Gram (Chana)"}
MANDI_WORDS = {"amravati": "Amravati", "अमरावती": "Amravati", "achalpur": "Achalpur", "अचलपूर": "Achalpur",
               "daryapur": "Daryapur", "दर्यापूर": "Daryapur", "akola": "Akola", "अकोला": "Akola",
               "yavatmal": "Yavatmal", "यवतमाळ": "Yavatmal", "washim": "Washim", "वाशिम": "Washim"}
CROP_MR = {"Cotton": "कापूस", "Soyabean": "सोयाबीन", "Tur (Arhar)": "तूर", "Gram (Chana)": "हरभरा"}
KW = {"arrival": ["arrival", "आवक"],
      "best": ["best", "highest", "which mandi", "where should", "net realization", "net realisation",
               "सर्वोत्तम", "जास्त भाव", "कोणत्या बाजार", "कोणती बाजार", "कुठे विक"],
      "week": ["this week", "week", "changed", "आठवड", "बदल"],
      "forecast": ["forecast", "predict", "next 7", "expected", "next week", "अंदाज", "पुढील"],
      "marathi": ["marathi", "मराठी"],
      "price": ["price", "rate", "भाव", "किंमत", "दर"]}


@dataclass
class Answer:
    text: str
    status: str = "ok"  # ok | unavailable | needs_info | unknown_intent
    sources: list = field(default_factory=list)


def _has(q, key):
    return any(w in q for w in KW[key])


def _find(q, table):
    for w, v in table.items():
        if w in q:
            return v
    return None


class Assistant:
    def __init__(self, bundle):
        self.b = bundle

    # ---- data tools -------------------------------------------------
    def _adv(self, crop, mandi):
        a = self.b.advisories
        r = a[(a["commodity"] == crop) & (a["market"] == mandi)]
        return None if r.empty else r.iloc[0]

    def _series(self, crop, mandi):
        p = self.b.prices
        d = p[(p["commodity"] == crop) & (p["market"] == mandi)]
        return d.groupby("date")["modal_price"].mean().sort_index()

    def _src(self, lang, date):
        lab = "Demo data (synthetic sample)" if self.b.synthetic else self.b.source_label
        return [f"{lab}, data as of {date}" if lang != MR else f"{lab}, माहिती {date} पर्यंतची"]

    # ---- routing ----------------------------------------------------
    def answer(self, question: str, lang: str = "English", profile: dict | None = None) -> Answer:
        q = (question or "").strip().lower()
        if re.search(r"[\u0900-\u097F]", q):
            lang = MR  # reply in the language the farmer wrote in
        if not q:
            return Answer(self._t(lang, "Please type a question.", "कृपया प्रश्न लिहा."), "needs_info")
        prof = profile or {}
        crop = _find(q, CROP_WORDS) or (prof["crops"][0] if prof.get("crops") else None)
        mandi = _find(q, MANDI_WORDS) or (prof["mandis"][0] if prof.get("mandis") else None)

        if _has(q, "arrival"):
            return self._arrivals(crop, mandi, lang)
        if _has(q, "best"):
            return self._best(crop, lang)
        if _has(q, "marathi") and (_has(q, "forecast") or "explain" in q or "समज" in q):
            return self._forecast(crop, mandi, lang, force_mr=True)
        if _has(q, "forecast"):
            return self._forecast(crop, mandi, lang)
        if _has(q, "week"):
            return self._week(crop, mandi, lang)
        if _has(q, "price"):
            return self._price(crop, mandi, lang)
        return Answer(self._t(lang, "I can answer questions about today's price, the best mandi, weekly price change, "
                                    "the 7-day forecast and arrivals. Try: \"What is today's cotton price in Achalpur?\"",
                              "मी आजचा भाव, सर्वोत्तम बाजार, आठवड्याचा बदल, ७ दिवसांचा अंदाज आणि आवक याबद्दल सांगू शकतो. "
                              "उदा: \"अचलपूरमध्ये आज कापसाचा भाव किती?\""), "unknown_intent")

    @staticmethod
    def _t(lang, en, mr):
        return mr if lang == MR else en

    def _need(self, lang, crop, mandi, need_mandi=True):
        if not crop or (need_mandi and not mandi):
            what_en = "the crop" if not crop else "the mandi"
            what_mr = "पीक" if not crop else "बाजार समिती"
            return Answer(self._t(lang, f"Please tell me {what_en} (for example: cotton, Achalpur).",
                                  f"कृपया {what_mr} सांगा (उदा. कापूस, अचलपूर)."), "needs_info")
        return None

    def _price(self, crop, mandi, lang):
        n = self._need(lang, crop, mandi)
        if n:
            return n
        s = self._series(crop, mandi)
        if s.empty:
            return self._missing(lang, crop, mandi)
        d = s.index[-1].date().isoformat()
        return Answer(self._t(lang, f"{crop} at {mandi}: ₹{s.iloc[-1]:,.0f} per quintal (latest data, {d}).",
                              f"{mandi} येथे {CROP_MR.get(crop, crop)}: ₹{s.iloc[-1]:,.0f} प्रति क्विंटल (ताजी माहिती, {d})."),
                      "ok", self._src(lang, d))

    def _missing(self, lang, crop, mandi):
        return Answer(self._t(lang, f"I don't have price data for {crop} at {mandi}.",
                              f"{mandi} येथील {CROP_MR.get(crop, crop)} साठी भावाची माहिती माझ्याकडे नाही."), "unavailable")

    def _week(self, crop, mandi, lang):
        n = self._need(lang, crop, mandi)
        if n:
            return n
        s = self._series(crop, mandi)
        if len(s) < 8:
            return self._missing(lang, crop, mandi)
        now, prev = float(s.iloc[-1]), float(s.iloc[-8])
        chg = (now - prev) / prev * 100
        d = s.index[-1].date().isoformat()
        return Answer(self._t(lang, f"{crop} at {mandi} moved from ₹{prev:,.0f} to ₹{now:,.0f} over the last 7 days ({chg:+.1f}%).",
                              f"{mandi} येथे {CROP_MR.get(crop, crop)} चा भाव गेल्या ७ दिवसांत ₹{prev:,.0f} वरून ₹{now:,.0f} झाला ({chg:+.1f}%)."),
                      "ok", self._src(lang, d))

    def _forecast(self, crop, mandi, lang, force_mr=False):
        n = self._need(lang, crop, mandi)
        if n:
            return n
        r = self._adv(crop, mandi)
        if r is None:
            return self._missing(lang, crop, mandi)
        d = str(r["last_date"])[:10]
        if force_mr or lang == MR:
            return Answer(f"{r['summary_mr']} (मॉडेल: {r['model']}, मागील चाचणीतील सरासरी चूक {r['mape']:.1f}%.)",
                          "ok", self._src(MR, d))
        return Answer(f"{r['summary_en']} (Model: {r['model']}; average back-test error {r['mape']:.1f}%, confidence {r['confidence']}.)",
                      "ok", self._src(lang, d))

    def _best(self, crop, lang):
        n = self._need(lang, crop, None, need_mandi=False)
        if n:
            return n
        q = finance.latest_quotes(self.b.prices, crop)
        if q.empty:
            return self._missing(lang, crop, "any mandi")
        top = q.loc[q["modal_price"].idxmax()]
        d = pd.to_datetime(q["date"]).max().date().isoformat()
        return Answer(self._t(lang,
                              f"For {crop}, the highest latest price is at {top['market']}: ₹{top['modal_price']:,.0f}/quintal. "
                              "Net realization also depends on your transport and other costs, which I don't know. "
                              "Use the Mandi Profit Navigator to enter them.",
                              f"{CROP_MR.get(crop, crop)} साठी सर्वाधिक ताजा भाव {top['market']} येथे आहे: ₹{top['modal_price']:,.0f}/क्विंटल. "
                              "निव्वळ मिळकत तुमच्या वाहतूक व इतर खर्चावर अवलंबून असते, जे मला माहीत नाही. "
                              "ते भरण्यासाठी 'बाजार नफा मार्गदर्शक' वापरा."),
                      "ok", self._src(lang, d))

    def _arrivals(self, crop, mandi, lang):
        if not has_arrivals(self.b.arrivals):
            return Answer(self._t(lang, "Arrival data is not available in the current data source, so I can't answer that.",
                                  "सध्याच्या डेटा स्रोतात आवकेची माहिती नाही, त्यामुळे मी याचे उत्तर देऊ शकत नाही."), "unavailable")
        n = self._need(lang, crop, mandi)
        if n:
            return n
        w = weekly_arrivals(self.b.arrivals, crop, mandi)
        if len(w) < 2:
            return self._missing(lang, crop, mandi)
        last, prev = float(w.iloc[-1]), float(w.iloc[-2])
        chg = (last - prev) / prev * 100 if prev else float("nan")
        d = self.b.arrivals["date"].max().date().isoformat()
        return Answer(self._t(lang, f"Weekly arrivals of {crop} at {mandi}: {last:,.0f} quintals this week vs {prev:,.0f} last week ({chg:+.0f}%).",
                              f"{mandi} येथे {CROP_MR.get(crop, crop)} ची साप्ताहिक आवक: या आठवड्यात {last:,.0f} क्विंटल, मागील आठवड्यात {prev:,.0f} ({chg:+.0f}%)."),
                      "ok", self._src(lang, d))
