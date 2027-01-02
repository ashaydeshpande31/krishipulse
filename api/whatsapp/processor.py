"""Inbound message processing: idempotency, consent/opt-out, guardian check, send, status tracking.

Minimal by design: the reply text comes from an injected `responder(farmer, text, language, now)`
so this module holds no price/forecast logic. Queue recovery, NLU and the intelligence service are
separate stages.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from kplib.log import log_event

from . import client as wa
from . import store as S
from .config import EN, MR, Settings
from .guardian import LIMIT, Decision, Guardian
from .store import Store, iso
from .webhook import Batch, InboundMessage, StatusUpdate

ANSWERED_DRY = "ANSWERED_DRY_RUN"   # recorded, but nothing was sent (WA_LIVE_SEND is off)
IGNORED = "IGNORED"

OPT_OUT = {"stop", "unsubscribe", "थांबा", "बंद", "थांबवा"}
OPT_IN = {"start", "subscribe", "सुरू", "सुरु"}

TEXTS = {
    "opt_out": {EN: "You have been unsubscribed from KrishiPulse messages. Send START to subscribe again.",
                MR: "तुम्ही KrishiPulse संदेशांमधून नोंदणी रद्द केली आहे. पुन्हा सुरू करण्यासाठी START पाठवा."},
    "opt_in": {EN: "Welcome back to KrishiPulse. Ask about a crop price, for example: cotton price in Achalpur.",
               MR: "KrishiPulse मध्ये पुन्हा स्वागत. पिकाचा भाव विचारा, उदा: अचलपूर कापूस भाव."},
    "limit_notice": {
        EN: "🌱 KrishiPulse has temporarily reached its free messaging allowance. Your question has been received "
            "and saved. We will respond when messaging becomes available again. Thank you for your patience.",
        MR: "🌱 KrishiPulse ची मोफत मेसेज मर्यादा सध्या पूर्ण झाली आहे. तुमचा प्रश्न सुरक्षितपणे जतन केला आहे. "
            "मेसेजिंग पुन्हा उपलब्ध झाल्यावर आम्ही उत्तर देऊ. धन्यवाद!"},
    "media_off": {EN: "I received your photo or file, but reading photos and PDFs is not switched on yet. "
                      "Please type your question, for example: cotton price in Akola.",
                  MR: "तुमचा फोटो/फाईल मिळाली, पण फोटो आणि PDF वाचण्याची सुविधा अजून सुरू नाही. "
                      "कृपया प्रश्न टाइप करा, उदा: अकोला कापूस भाव."},
    "voice_unavailable": {EN: "Voice messages are not enabled yet. Please type your question.",
                          MR: "व्हॉइस मेसेज सध्या उपलब्ध नाहीत. कृपया तुमचा प्रश्न टाइप करा."},
}


def detect_language(text: str, default: str = EN) -> str:
    """Marathi if the message contains Devanagari, otherwise the farmer's saved language."""
    return MR if re.search(r"[\u0900-\u097F]", text or "") else default


def _word(text: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F]+", "", (text or "").strip().lower())


class Processor:
    def __init__(self, settings: Settings, store: Store, client, responder, guardian: Guardian | None = None,
                 stt=None, media=None):
        self.s, self.store, self.client, self.responder = settings, store, client, responder
        self.media = media   # reads photos and PDFs (api/whatsapp/media.py); None = not switched on
        self.guardian = guardian or Guardian(settings, store)
        self.stt = stt

    # ---- entry points ---------------------------------------------------
    def handle_batch(self, batch: Batch, now: datetime) -> list[tuple[str, str]]:
        results = [(m.wamid, self.handle_inbound(m, now)) for m in batch.messages]
        for st in batch.statuses:
            self.handle_status(st)
        return results

    def handle_status(self, st: StatusUpdate) -> bool:
        """Apply a delivery status from Meta. Idempotent: a repeated status changes nothing."""
        mapped = {"sent": S.SENT, "delivered": S.DELIVERED, "read": S.READ, "failed": S.FAILED}[st.status]
        changed = self.store.apply_delivery_status(st.wamid, mapped, st.timestamp, st.error)
        if mapped == S.FAILED and changed:
            log_event("whatsapp delivery failed", level=40, wamid=st.wamid, error=st.error[:80])
        return changed

    def handle_inbound(self, msg: InboundMessage, now: datetime) -> str:
        """Process one verified inbound message. Returns the resulting inbound status."""
        if self.s.phone_number_id and msg.phone_number_id and msg.phone_number_id != self.s.phone_number_id:
            return IGNORED  # addressed to a different number
        text, via_voice = msg.text, False
        farmer, _ = self.store.get_or_create_farmer(msg.phone, detect_language(msg.text), now)
        fid, lang = farmer["id"], farmer["language"]
        if not self.store.insert_inbound(msg.wamid, fid, msg.type, text, lang, via_voice, now):
            log_event("duplicate webhook ignored", farmer=fid)
            return S.DUPLICATE
        received = min(msg.timestamp, now)
        self.store.update_farmer(fid, last_inbound_at=iso(received))
        farmer = self.store.get_farmer(fid)

        if msg.type == "audio":
            text, via_voice = self._transcribe(msg), True
        lang = detect_language(text, lang)
        if lang != farmer["language"]:
            self.store.update_farmer(fid, language=lang)
        self.store.set_inbound(msg.wamid, text=text, language=lang)
        word = _word(text)

        # Consent first: opt-out is honoured before anything else.
        if word in OPT_OUT:
            self.store.update_farmer(fid, opted_out=1, opted_out_at=iso(now))
            self._finish(msg.wamid, S.OPTED_OUT, now)
            self._send_confirmation(farmer, "opt_out", lang, now)
            return S.OPTED_OUT
        if farmer["opted_out"]:
            if word not in OPT_IN:
                self._finish(msg.wamid, S.OPTED_OUT, now)
                return S.OPTED_OUT
            self.store.update_farmer(fid, opted_out=0, opted_out_at=None)
            farmer = self.store.get_farmer(fid)
            return self._reply(farmer, msg.wamid, TEXTS["opt_in"][lang], "reply", lang, now)

        if self.store.count_recent_inbound(fid, now - timedelta(seconds=60)) > self.s.rate_limit_per_min:
            self._finish(msg.wamid, S.RATE_LIMITED, now)
            return S.RATE_LIMITED

        if msg.attachment is not None:
            return self._handle_attachment(farmer, msg, text, lang, now)
        if msg.type == "audio" and not text:
            return self._reply(farmer, msg.wamid, TEXTS["voice_unavailable"][lang], "reply", lang, now)
        if not text:
            self._finish(msg.wamid, S.NO_REPLY, now)
            return S.NO_REPLY

        decision = self.guardian.decide(farmer, now)
        if not decision.allow:
            return self._queue(farmer, msg.wamid, decision.reason, lang, now)
        body = self.responder(farmer, text, lang, now)
        return self._deliver(farmer, msg.wamid, body, "reply", decision, now)

    # ---- helpers --------------------------------------------------------
    def _handle_attachment(self, farmer: dict, msg: InboundMessage, caption: str, lang: str, now: datetime) -> str:
        """A photo or PDF. The file is read once for this reply and is never written to the database."""
        att, msg.attachment = msg.attachment, None
        decision = self.guardian.decide(farmer, now)
        if not decision.allow:
            return self._queue(farmer, msg.wamid, decision.reason, lang, now)
        body = self.media.read(att, caption, lang) if self.media is not None else TEXTS["media_off"][lang]
        return self._deliver(farmer, msg.wamid, body, "reply", decision, now)

    def _send(self, phone: str, payload: dict, body, decision):
        """Send the reply text. A reply that carries a chart or PDF goes out as the file with the text as its caption
        (bridge mode only); if that fails the plain text is sent instead, so the farmer always gets the answer.
        Returns (result, number of files sent). The files are not stored anywhere."""
        files = getattr(body, "files", ())
        can_file = bool(files) and hasattr(self.client, "send_file") and decision.category != "template"
        if not can_file:
            return self.client.send(payload), 0
        captioned = len(str(body)) <= 900          # a long text is sent as text first and the files follow without a caption
        res, done = None, 0
        if captioned:
            res = self.client.send_file(phone, files[0], str(body))
            done = 1 if res.ok else 0
        if res is None or not res.ok:
            res = self.client.send(payload)
        if res.ok and not res.dry_run:
            for f in files[done:]:
                extra = self.client.send_file(phone, f, "")     # best effort: the text has already been delivered
                done += 1 if extra.ok else 0
        return res, done

    def _finish(self, wamid: str, status: str, now: datetime, error: str = ""):
        self.store.set_inbound(wamid, status=status, processed_at=iso(now), error=error)

    def _transcribe(self, msg: InboundMessage) -> str:
        if not getattr(self.stt, "available", False):
            return ""
        media = self.client.download_media(msg.media_id)
        return (self.stt.transcribe(media[0], media[1]) or "") if media else ""

    def _queue(self, farmer: dict, wamid: str, reason: str, lang: str, now: datetime) -> str:
        """Store the question for later; make NO API call (except an optional free-form limit notice)."""
        status = S.QUEUED_LIMIT if reason == LIMIT else S.QUEUED_WINDOW
        self._finish(wamid, status, now)
        log_event("message queued", farmer=farmer["id"], status=status)
        self.guardian.check_thresholds(now)
        if reason == LIMIT:
            self._maybe_limit_notice(farmer, lang, now)
        return status

    def _maybe_limit_notice(self, farmer: dict, lang: str, now: datetime):
        """Only if the admin enabled it, and at most once per farmer per period (never a repeated call)."""
        p = self.guardian.policy()
        period = self.guardian.usage(now)["period"]
        if not p.limit_notice or farmer["limit_notice_period"] == period or not self.guardian.window_open(farmer, now):
            return
        self.store.update_farmer(farmer["id"], limit_notice_period=period)
        # The one send allowed past the limit, and only because the admin enabled it.
        self._deliver(farmer, None, TEXTS["limit_notice"][lang], "notice", Decision(True, "service", False), now)

    def _send_confirmation(self, farmer: dict, key: str, lang: str, now: datetime):
        """Opt-out confirmation: sent only if the guardian would allow a normal reply."""
        decision = self.guardian.decide(farmer, now)
        if decision.allow and not decision.billable:
            self._deliver(farmer, None, TEXTS[key][lang], "notice", decision, now)

    def _reply(self, farmer, wamid, body, kind, lang, now) -> str:
        decision = self.guardian.decide(farmer, now)
        if not decision.allow:
            return self._queue(farmer, wamid, decision.reason, lang, now)
        return self._deliver(farmer, wamid, body, kind, decision, now)

    def _deliver(self, farmer: dict, in_reply_to: str | None, body: str, kind: str, decision, now: datetime) -> str:
        """Create the outbound row (unique per inbound), call the API once (with retries inside the client)."""
        fid, phone = farmer["id"], self.store.farmer_phone(farmer["id"])
        if decision.category == "template":  # outside the window only an approved template may be sent
            payload = wa.template_payload(phone, self.s.template_name, self.s.template_lang, [body])
        else:
            payload = wa.text_payload(phone, body)
        files = getattr(body, "files", ())
        oid = self.store.create_outbound(fid, kind, str(body), {"type": "text", **({"files": [f.name for f in files]} if files else {})},
                                         decision.category, S.PENDING, now, in_reply_to)
        if oid is None:
            return S.DUPLICATE  # a reply to this message already exists: never answer twice
        res, sent_files = self._send(phone, payload, body, decision)
        if res.dry_run:
            self.store.update_outbound(oid, status=S.DRY_RUN)
            if in_reply_to:
                self._finish(in_reply_to, ANSWERED_DRY, now)
            return ANSWERED_DRY
        if res.ok:
            self.store.update_outbound(oid, wamid=res.wamid, status=S.SENT, attempts=res.attempts, sent_at=iso(now),
                                       billable=int(decision.billable))
            if in_reply_to:
                self._finish(in_reply_to, S.ANSWERED, now)
            self.guardian.check_thresholds(now)
            return S.ANSWERED
        self.store.update_outbound(oid, status=S.FAILED, attempts=res.attempts, error=res.error, failed_at=iso(now))
        if in_reply_to:
            self._finish(in_reply_to, S.SEND_FAILED, now, res.error)
            self.store.set_inbound(in_reply_to, retries=res.attempts)
        log_event("reply failed", farmer=fid, status_code=res.status_code, attempts=res.attempts)
        return S.SEND_FAILED
