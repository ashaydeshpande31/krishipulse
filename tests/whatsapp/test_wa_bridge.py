"""QR bridge mode (WhatsApp Web through whatsapp-bridge/): no Meta credentials, daily cap, no 24 hour window.
The bridge itself is mocked; nothing is sent anywhere."""
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from kplib.data import load_bundle

from api.main import create_app
from api.whatsapp import admin as adm
from api.whatsapp import store as S
from api.whatsapp.client import BridgeClient, opaque_id, DryRunClient, WhatsAppClient, make_client, text_payload
from api.whatsapp.config import Settings
from api.whatsapp.guardian import Guardian, LIMIT
from wa_helpers import FakeSession

BUNDLE = load_bundle()
TOKEN = "bridge-token-for-tests"
PHONE = "919800000001"


def cfg(tmp_path, **kw):
    base = dict(transport="bridge", bridge_token=TOKEN, live_send=True, db_path=str(tmp_path / "b.db"),
                phone_salt="salt", allowance=50, daily_cap=3, admin_token="admin-secret", backoff_base_s=0,
                rate_limit_per_min=50)
    base.update(kw)
    return Settings(**base)


class Resp:
    def __init__(self, code, data):
        self.status_code, self._d, self.headers = code, data, {}

    def json(self):
        return self._d


class BridgeSession:
    """Pretends to be the Node bridge's /send endpoint."""
    def __init__(self, script=None):
        self.posts, self.script = [], list(script or [])

    def post(self, url, json=None, headers=None, timeout=None):
        self.posts.append({"url": url, "json": json, "headers": headers})
        if self.script:
            return self.script.pop(0)
        return Resp(200, {"id": f"true_{json['to']}@c.us_MSG{len(self.posts)}"})


def inbound(c, n, text="cotton price akola", phone=PHONE, token=TOKEN, ts=None):
    body = {"id": f"true_{phone}@c.us_IN{n}", "from": f"{phone}@c.us", "text": text, "type": "text",
            "timestamp": ts or int(time.time())}
    return c.post("/bridge/inbound", json=body, headers={"X-Bridge-Token": token} if token else {})


@pytest.fixture
def svc(tmp_path):
    s = cfg(tmp_path)
    sess = BridgeSession()
    app = create_app(s, BridgeClient(s, sess), lambda: BUNDLE)
    return TestClient(app), app, sess


def test_settings_from_env_and_secrets_hidden():
    s = Settings.from_env({"WA_TRANSPORT": "bridge", "WA_BRIDGE_TOKEN": "x" * 16, "WA_DAILY_CAP": "7", "WA_LIVE_SEND": "1"})
    assert s.is_bridge and s.daily_cap == 7 and s.credentials_ready()
    assert s.public()["bridge_token"] == "set" and "x" * 16 not in json.dumps(s.public())
    assert Settings.from_env({}).transport == "meta" and not Settings.from_env({}).is_bridge
    assert Settings.from_env({"WA_TRANSPORT": "nonsense"}).transport == "meta"


def test_make_client_picks_the_right_transport(tmp_path):
    assert isinstance(make_client(cfg(tmp_path, live_send=False)), DryRunClient)
    assert isinstance(make_client(cfg(tmp_path), BridgeSession()), BridgeClient)
    assert isinstance(make_client(cfg(tmp_path, bridge_token="")), DryRunClient)  # not configured: never sends
    meta = Settings(transport="meta", verify_token="v", app_secret="a", access_token="t", phone_number_id="1", live_send=True)
    assert isinstance(make_client(meta, FakeSession()), WhatsAppClient)


def test_bridge_client_sends_text_with_token_and_returns_id(tmp_path):
    s, sess = cfg(tmp_path), BridgeSession()
    res = BridgeClient(s, sess).send(text_payload(PHONE, "hello"))
    assert res.ok and res.wamid == opaque_id(f"true_{PHONE}@c.us_MSG1") and PHONE not in res.wamid
    call = sess.posts[0]
    assert call["url"] == "http://127.0.0.1:3001/send" and call["json"] == {"to": PHONE, "text": "hello"}
    assert call["headers"]["X-Bridge-Token"] == TOKEN


def test_bridge_client_failures(tmp_path):
    s = cfg(tmp_path)
    assert not BridgeClient(s, BridgeSession()).send({"type": "template", "to": PHONE}).ok       # templates are Meta-only
    not_linked = BridgeSession([Resp(503, {"error": "not linked"})] * 3)
    r = BridgeClient(s, not_linked, sleeper=lambda x: None).send(text_payload(PHONE, "hi"))
    assert not r.ok and r.retryable and len(not_linked.posts) == 3                                # retried, then gave up
    refused = BridgeSession([Resp(403, {"error": "number not in allowlist"})])
    r = BridgeClient(s, refused).send(text_payload(PHONE, "hi"))
    assert not r.ok and not r.retryable and "allowlist" in r.error and len(refused.posts) == 1    # no retry on 403

    class Boom:
        def post(self, *a, **k):
            raise ConnectionError("down")
    r = BridgeClient(s, Boom(), sleeper=lambda x: None).send(text_payload(PHONE, "hi"))
    assert not r.ok and r.error == "ConnectionError"


def test_inbound_endpoint_needs_the_token_and_validates(svc):
    c, _, sess = svc
    assert inbound(c, 1, token=None).status_code == 401
    assert inbound(c, 1, token="wrong").status_code == 401
    assert c.post("/bridge/inbound", content=b"{bad", headers={"X-Bridge-Token": TOKEN}).status_code == 400
    assert c.post("/bridge/inbound", json={"text": "x"}, headers={"X-Bridge-Token": TOKEN}).status_code == 400
    assert sess.posts == []


def test_inbound_endpoint_is_off_outside_bridge_mode(tmp_path):
    s = Settings(db_path=str(tmp_path / "m.db"), verify_token="v", app_secret="a", bridge_token=TOKEN)  # transport meta
    c = TestClient(create_app(s, DryRunClient(), lambda: BUNDLE))
    assert inbound(c, 1).status_code == 401


def test_message_is_answered_through_the_bridge_once(svc):
    c, app, sess = svc
    assert inbound(c, 1).status_code == 200
    assert len(sess.posts) == 1
    sent = sess.posts[0]["json"]
    assert sent["to"] == PHONE and "Akola" in sent["text"] and "demo" in sent["text"].lower()
    assert inbound(c, 1).status_code == 200            # same message id again: never answered twice
    assert len(sess.posts) == 1
    assert app.state.store.get_inbound(opaque_id(f"true_{PHONE}@c.us_IN1"))["status"] == "ANSWERED"


def test_no_24_hour_window_in_bridge_mode(tmp_path):
    s = cfg(tmp_path)
    store = S.Store(s.db_path, s.phone_salt)
    now = datetime.now(timezone.utc)
    f, _ = store.get_or_create_farmer(PHONE, "en", now - timedelta(days=5))
    store.update_farmer(f["id"], last_inbound_at=S.iso(now - timedelta(days=5)))  # last wrote 5 days ago
    d = Guardian(s, store).decide(store.get_farmer(f["id"]), now)
    assert d.allow and not d.billable and d.category == "service"
    meta = Settings(transport="meta", db_path=str(tmp_path / "m.db"))
    mstore = S.Store(meta.db_path, meta.phone_salt)
    mf, _ = mstore.get_or_create_farmer(PHONE, "en", now - timedelta(days=5))
    mstore.update_farmer(mf["id"], last_inbound_at=S.iso(now - timedelta(days=5)))
    assert not Guardian(meta, mstore).decide(mstore.get_farmer(mf["id"]), now).allow  # Meta mode still enforces it


def test_daily_cap_stops_sending_then_queues_and_recovers(svc, tmp_path):
    c, app, sess = svc
    for n in range(1, 6):
        assert inbound(c, n, phone=f"91980000000{n}").status_code == 200
    assert len(sess.posts) == 3                                        # daily_cap = 3: no 4th call to the bridge
    queued = app.state.store.list_inbound(S.QUEUED_STATUSES)
    assert len(queued) == 2 and {q["status"] for q in queued} == {"QUEUED_DUE_TO_LIMIT"}
    snap = adm.snapshot(app.state.settings, app.state.store, datetime.now(timezone.utc))
    assert snap["connection"]["transport"] == "bridge" and "QR bridge" in snap["connection"]["mode"]
    assert "9198000000" not in json.dumps(snap) and TOKEN not in json.dumps(snap)  # ids are hashed: no numbers
    # a higher cap later (new day or the admin raises it) lets recovery answer them, once each
    app.state.settings.daily_cap = 10
    r = c.post("/admin/recover", headers={"X-Admin-Token": "admin-secret"}).json()
    assert r["answered"] == 2 and len(sess.posts) == 5
    assert c.post("/admin/recover", headers={"X-Admin-Token": "admin-secret"}).json()["answered"] == 0


def test_bridge_down_is_recorded_not_lost(tmp_path):
    s = cfg(tmp_path)
    sess = BridgeSession([Resp(503, {"error": "not linked"})] * 3)
    c = TestClient(create_app(s, BridgeClient(s, sess, sleeper=lambda x: None), lambda: BUNDLE))
    assert inbound(c, 1).status_code == 200
    assert c.app.state.store.get_inbound(opaque_id(f"true_{PHONE}@c.us_IN1"))["status"] == "SEND_FAILED"


def test_dry_run_default_in_bridge_mode_sends_nothing(tmp_path):
    s = cfg(tmp_path, live_send=False)
    c = TestClient(create_app(s, None, lambda: BUNDLE))
    assert inbound(c, 1).status_code == 200
    assert c.app.state.store.list_outbound()[0]["status"] == "DRY_RUN"
    assert adm.connection(s)["mode"].startswith("DRY RUN")


def test_alternative_variable_names_are_accepted():
    s = Settings.from_env({"WA_DB_PATH": "x.db", "WA_ADMIN_TOKEN": "adm", "WA_ALLOWANCE": "7"})
    assert (s.db_path, s.admin_token, s.allowance) == ("x.db", "adm", 7)
    k = Settings.from_env({"KP_WA_DB": "k.db", "WA_DB_PATH": "x.db", "KP_ADMIN_TOKEN": "kadm", "WA_ADMIN_TOKEN": "adm",
                           "WA_FREE_ALLOWANCE": "9", "WA_ALLOWANCE": "7"})
    assert (k.db_path, k.admin_token, k.allowance) == ("k.db", "kadm", 9)   # the documented names win
