"""Fixtures for the WhatsApp tests. Meta is always mocked; sleeping is replaced by a recorder."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, Path(__file__).resolve().parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from api.whatsapp.client import WhatsAppClient  # noqa: E402
from api.whatsapp.config import Settings  # noqa: E402
from api.whatsapp.guardian import Guardian  # noqa: E402
from api.whatsapp.processor import Processor  # noqa: E402
from api.whatsapp.store import Store  # noqa: E402
from wa_helpers import FAKE_SECRET, FAKE_TOKEN, FakeSession  # noqa: E402


class Env:
    """Everything wired together with a mocked Meta API."""

    def __init__(self, tmp_path, **overrides):
        base = dict(verify_token="verify-me", app_secret=FAKE_SECRET, access_token=FAKE_TOKEN,
                    phone_number_id="1000", live_send=True, db_path=str(tmp_path / "wa.db"), phone_salt="salt",
                    allowance=10, backoff_base_s=1.0, max_retries=3, rate_limit_per_min=50)
        base.update(overrides)
        self.settings = Settings(**base)
        self.store = Store(self.settings.db_path, self.settings.phone_salt)
        self.session, self.sleeps, self.answers = FakeSession(), [], []
        self.client = WhatsAppClient(self.settings, self.session, sleeper=self.sleeps.append)
        self.guardian = Guardian(self.settings, self.store)
        self.proc = Processor(self.settings, self.store, self.client, self._respond, self.guardian)

    def _respond(self, farmer, text, lang, now):
        self.answers.append(text)
        return f"ANSWER:{text}"

    def farmer(self, phone="919800000001"):
        from api.whatsapp.store import farmer_id
        return self.store.get_farmer(farmer_id(phone, self.settings.phone_salt))


@pytest.fixture
def make_env(tmp_path):
    return lambda **kw: Env(tmp_path, **kw)


@pytest.fixture
def env(make_env):
    return make_env()
