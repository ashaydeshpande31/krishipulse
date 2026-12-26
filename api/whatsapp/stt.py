"""Speech-to-text provider hook for WhatsApp voice notes.

Providers: "none" (default; voice notes get a polite "please type" reply) and "http" (POST the audio
to STT_URL with an optional bearer token; the endpoint returns {"text": "..."}). Any self-hosted or
Databricks Model Serving speech model can sit behind that URL. No provider is bundled or paid.
Text-to-speech is not implemented.
"""
from __future__ import annotations

from kplib.log import log_event

from .config import Settings


class NoSTT:
    available = False

    def transcribe(self, audio: bytes, mime: str, language: str | None = None):
        return None


class HttpSTT:
    available = True

    def __init__(self, url: str, token: str = "", session=None, timeout: float = 20.0):
        if session is None:
            import requests
            session = requests.Session()
        self.url, self.token, self.session, self.timeout = url, token, session, timeout

    def transcribe(self, audio: bytes, mime: str, language: str | None = None):
        headers = {"Content-Type": mime or "audio/ogg"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if language:
            headers["X-Language"] = language
        try:
            r = self.session.post(self.url, data=audio, headers=headers, timeout=self.timeout)
            if r.status_code != 200:
                return None
            text = str(r.json().get("text", "")).strip()
            return text or None
        except Exception as e:
            log_event("stt failed", level=40, error=type(e).__name__)
            return None


def make_stt(settings: Settings, session=None):
    if settings.stt_provider == "http" and settings.stt_url:
        return HttpSTT(settings.stt_url, settings.stt_token, session)
    return NoSTT()
