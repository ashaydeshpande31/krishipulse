"""Configuration from environment variables. Secrets are never logged or returned by `public()`."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone

EN, MR = "en", "mr"

# Defaults chosen for a zero-budget deployment: nothing is sent unless explicitly switched on.
RUNTIME_KEYS = {"allowance": int, "warn_pct": int, "high_pct": int, "limit_pct": int,
                "allow_paid": bool, "auto_queue": bool, "limit_notice": bool, "reset_day": int}


def _bool(v, default=False) -> bool:
    if v is None or v == "":
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def _int(v, default: int) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _float(v, default: float) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Settings:
    # Meta credentials (server-side only)
    verify_token: str = ""
    app_secret: str = ""
    access_token: str = ""
    phone_number_id: str = ""
    api_version: str = "v21.0"
    graph_base: str = "https://graph.facebook.com"
    # How replies leave the machine: "meta" = official Cloud API (above credentials);
    # "bridge" = WhatsApp Web linked by QR scan through whatsapp-bridge/ (unofficial; use a spare number).
    transport: str = "meta"
    bridge_url: str = "http://127.0.0.1:3001"
    bridge_token: str = ""
    daily_cap: int = 100             # bridge mode: most replies per rolling 24 hours (ban-safety cap)
    live_send: bool = False          # False = dry run: replies are recorded as DRY_RUN, never sent
    allow_unsigned: bool = False     # local development only
    # Admin and storage
    admin_token: str = ""
    db_path: str = ".krishipulse/whatsapp.db"
    phone_salt: str = "change-me"
    # Guardian defaults (admin can change the RUNTIME_KEYS in the dashboard)
    allowance: int = 1000
    warn_pct: int = 80
    high_pct: int = 90
    limit_pct: int = 100
    allow_paid: bool = False
    auto_queue: bool = True
    limit_notice: bool = False
    reset_day: int = 1
    rates: dict = field(default_factory=dict)   # e.g. {"template_utility": 0.0}; empty = unknown
    template_name: str = ""          # approved template for out-of-window messages (paid)
    template_lang: str = "en"
    # Behaviour
    window_hours: int = 24
    queue_max_age_hours: int = 72
    max_retries: int = 3
    backoff_base_s: float = 1.0
    timeout_s: float = 10.0
    rate_limit_per_min: int = 8
    max_proactive_per_day: int = 2
    send_interval_s: float = 1.0
    queue_batch: int = 20
    queue_interval_s: int = 300
    # Speech to text (provider hook; "none" = voice notes get a "please type" reply)
    stt_provider: str = "none"
    stt_url: str = ""
    stt_token: str = ""
    # Optional AI reader for photos, PDFs and free-form questions (Google Gemini API). The key lives only in the
    # environment. Without it the assistant still works; photos and PDFs just get an honest "not switched on" reply.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    media_max_bytes: int = 6_000_000

    @classmethod
    def from_env(cls, env=None) -> "Settings":
        e = os.environ if env is None else env
        try:
            rates = json.loads(e.get("WA_RATES_JSON") or "{}")
            rates = rates if isinstance(rates, dict) else {}
        except ValueError:
            rates = {}
        d = cls()
        return cls(
            verify_token=e.get("WA_VERIFY_TOKEN", ""), app_secret=e.get("WA_APP_SECRET", ""),
            access_token=e.get("WA_ACCESS_TOKEN", ""), phone_number_id=e.get("WA_PHONE_NUMBER_ID", ""),
            api_version=e.get("WA_API_VERSION", d.api_version), graph_base=e.get("WA_GRAPH_BASE", d.graph_base),
            transport=("bridge" if e.get("WA_TRANSPORT", "meta").strip().lower() == "bridge" else "meta"),
            bridge_url=e.get("WA_BRIDGE_URL", d.bridge_url), bridge_token=e.get("WA_BRIDGE_TOKEN", ""),
            daily_cap=_int(e.get("WA_DAILY_CAP"), d.daily_cap),
            live_send=_bool(e.get("WA_LIVE_SEND")), allow_unsigned=_bool(e.get("WA_ALLOW_UNSIGNED")),
            admin_token=e.get("KP_ADMIN_TOKEN") or e.get("WA_ADMIN_TOKEN", ""),
            db_path=e.get("KP_WA_DB") or e.get("WA_DB_PATH") or d.db_path,
            phone_salt=e.get("WA_PHONE_SALT", d.phone_salt),
            allowance=_int(e.get("WA_FREE_ALLOWANCE") or e.get("WA_ALLOWANCE"), d.allowance), warn_pct=_int(e.get("WA_WARN_PCT"), 80),
            high_pct=_int(e.get("WA_HIGH_PCT"), 90), limit_pct=_int(e.get("WA_LIMIT_PCT"), 100),
            allow_paid=_bool(e.get("WA_ALLOW_PAID")), auto_queue=_bool(e.get("WA_AUTO_QUEUE"), True),
            limit_notice=_bool(e.get("WA_LIMIT_NOTICE")), reset_day=_int(e.get("WA_RESET_DAY"), 1),
            rates=rates, template_name=e.get("WA_TEMPLATE_NAME", ""), template_lang=e.get("WA_TEMPLATE_LANG", "en"),
            window_hours=_int(e.get("WA_WINDOW_HOURS"), 24), queue_max_age_hours=_int(e.get("WA_QUEUE_MAX_AGE_H"), 72),
            max_retries=_int(e.get("WA_MAX_RETRIES"), 3), backoff_base_s=_float(e.get("WA_BACKOFF_BASE_S"), 1.0),
            timeout_s=_float(e.get("WA_TIMEOUT_S"), 10.0), rate_limit_per_min=_int(e.get("WA_RATE_LIMIT_PER_MIN"), 8),
            max_proactive_per_day=_int(e.get("WA_MAX_PROACTIVE_PER_DAY"), 2),
            send_interval_s=_float(e.get("WA_SEND_INTERVAL_S"), 1.0), queue_batch=_int(e.get("WA_QUEUE_BATCH"), 20),
            queue_interval_s=_int(e.get("WA_QUEUE_INTERVAL_S"), 300),
            stt_provider=e.get("STT_PROVIDER", "none"), stt_url=e.get("STT_URL", ""), stt_token=e.get("STT_TOKEN", ""),
            gemini_api_key=e.get("GEMINI_API_KEY", ""), gemini_model=e.get("GEMINI_MODEL") or d.gemini_model,
            media_max_bytes=_int(e.get("WA_MEDIA_MAX_BYTES"), d.media_max_bytes))

    def public(self) -> dict:
        """Settings safe to show in the dashboard: secrets are reported only as set / not set."""
        secret = {"verify_token", "app_secret", "access_token", "admin_token", "phone_salt", "stt_token",
                  "bridge_token", "gemini_api_key"}
        out = {}
        for f in fields(self):
            v = getattr(self, f.name)
            out[f.name] = ("set" if v else "not set") if f.name in secret else v
        return out

    @property
    def is_bridge(self) -> bool:
        return self.transport == "bridge"

    def credentials_ready(self) -> bool:
        if self.is_bridge:  # no Meta credentials exist in this mode: the QR link is the login
            return bool(self.bridge_token and self.bridge_url)
        return bool(self.access_token and self.phone_number_id and self.app_secret and self.verify_token)
