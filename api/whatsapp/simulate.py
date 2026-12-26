"""A SIMULATION of KrishiPulse Anywhere with a mock Meta API. No network, no real messages, no tokens.

It exists so the free-tier guardian, the queue and the answers can be seen working (for example in the
Streamlit page or a demo video) without a WhatsApp business account. Everything it produces is labelled
as simulated in the page; it is never presented as real WhatsApp traffic.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .client import WhatsAppClient
from .config import EN, MR, Settings
from .guardian import Guardian
from .intelligence import IntelligenceService
from .processor import Processor
from .recovery import recover_queue
from .store import Store
from .webhook import InboundMessage

FAKE_PHONES = ["919000000001", "919000000002", "919000000003"]  # obviously fake numbers


class _Resp:
    def __init__(self, n):
        self.status_code, self.headers, self._n = 200, {}, n

    def json(self):
        return {"messages": [{"id": f"wamid.SIM{self._n}"}]}


class MockMeta:
    """Stands in for requests.Session: accepts every message and records it."""

    def __init__(self):
        self.posts = []

    def post(self, url, json=None, headers=None, timeout=None, data=None):
        self.posts.append(json)
        return _Resp(len(self.posts))

    def get(self, *a, **k):
        raise RuntimeError("no media in the simulation")


class Simulation:
    def __init__(self, db_path: str, bundle_loader=None, allowance: int = 6, now: datetime | None = None):
        self.now = now or datetime.now(timezone.utc)
        mock = "-".join(["not", "a", "real", "value"])  # the mock session accepts anything; no real credential exists here
        self.settings = Settings(verify_token=mock, app_secret=mock, access_token=mock, phone_number_id="1",
                                 live_send=True, db_path=db_path, phone_salt="sim-salt", allowance=allowance,
                                 rate_limit_per_min=100, backoff_base_s=0, send_interval_s=0)
        self.store = Store(db_path, self.settings.phone_salt)
        self.meta = MockMeta()
        self.client = WhatsAppClient(self.settings, self.meta, sleeper=lambda s: None)
        self.service = IntelligenceService(self.store, bundle_loader)
        self.guardian = Guardian(self.settings, self.store)
        self.proc = Processor(self.settings, self.store, self.client, self.service.respond, self.guardian)
        self._n = 0

    def send(self, phone: str, text: str, repeat_wamid: str | None = None) -> str:
        self._n += 1
        m = InboundMessage(wamid=repeat_wamid or f"wamid.SIMIN{self._n}", phone=phone, timestamp=self.now,
                           type="text", text=text, phone_number_id="1")
        return self.proc.handle_inbound(m, self.now)

    def run_script(self) -> list[tuple[str, str, str]]:
        """A short scripted day: English and Marathi questions, one duplicate webhook, then the limit."""
        a, b, c = FAKE_PHONES
        script = [(a, "आज अचलपूरमध्ये कापसाचा भाव किती आहे?"), (b, "Which mandi has the best price for cotton?"),
                  (c, "QTY 10"), (a, "अकोला कापूस अंदाज"), (b, "cotton forecast akola"),
                  (c, "sell today or wait cotton akola"), (b, "compare mandi cotton"),
                  (a, "सोयाबीन अमरावती भाव"), (c, "soybean price amravati")]
        out = []
        for phone, text in script:
            out.append((phone[-2:], text, self.send(phone, text)))
            if text == "Which mandi has the best price for cotton?":  # Meta retries the same webhook
                out.append((phone[-2:], "(same webhook delivered again)", self.send(phone, text, f"wamid.SIMIN{self._n}")))
        return out

    def recover(self, new_allowance: int | None = None) -> dict:
        if new_allowance is not None:
            self.store.set_setting("allowance", int(new_allowance))
        return recover_queue(self.proc, self.service.respond, self.now, sleeper=lambda s: None)


__all__ = ["Simulation", "FAKE_PHONES", "EN", "MR"]
