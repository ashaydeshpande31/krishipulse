"""FastAPI service, admin helpers and the deployed copy of api/. Meta is mocked; nothing is sent."""
import filecmp
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from kplib.data import load_bundle

from api.main import create_app
from api.whatsapp import admin as adm
from api.whatsapp import store as S
from api.whatsapp.client import WhatsAppClient
from api.whatsapp.config import Settings
from api.whatsapp.webhook import sign
from wa_helpers import FAKE_SECRET, FAKE_TOKEN, FakeSession, err, meta_payload, raw_text

BUNDLE = load_bundle()
ADMIN = {"X-Admin-Token": "admin-secret"}


@pytest.fixture
def svc(tmp_path):
    settings = Settings(verify_token="verify-me", app_secret=FAKE_SECRET, access_token=FAKE_TOKEN, phone_number_id="1000",
                        live_send=True, db_path=str(tmp_path / "api.db"), phone_salt="salt", allowance=3,
                        admin_token="admin-secret", rate_limit_per_min=50, backoff_base_s=0)
    session = FakeSession()
    client = WhatsAppClient(settings, session, sleeper=lambda s: None)
    app = create_app(settings, client, lambda: BUNDLE)
    return TestClient(app), app, session


def post(c, payload, secret=FAKE_SECRET, headers=None):
    body = json.dumps(payload).encode()
    h = {"Content-Type": "application/json", **(headers or {})}
    if secret is not None:
        h["X-Hub-Signature-256"] = sign(body, secret)
    return c.post("/webhook/whatsapp", content=body, headers=h)


def text_payload(n, text="cotton price akola", phone="919800000001"):
    return meta_payload([raw_text(f"wamid.API{n}", phone, text, ts=int(time.time()))])


def test_health_and_verification(svc):
    c, _, _ = svc
    assert c.get("/health").json()["status"] == "ok"
    ok = c.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "1234"})
    assert ok.status_code == 200 and ok.text == "1234"
    bad = c.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "1234"})
    assert bad.status_code == 403


def test_unsigned_or_wrongly_signed_posts_are_rejected(svc):
    c, _, session = svc
    assert post(c, text_payload(1), secret=None).status_code == 403
    assert post(c, text_payload(1), secret="wrong").status_code == 403
    assert session.posts == []


def test_signed_message_is_answered_from_data_exactly_once(svc):
    c, app, session = svc
    assert post(c, text_payload(1)).status_code == 200
    assert len(session.posts) == 1 and "Akola" in session.bodies()[0] and "Welcome to KrishiPulse" in session.bodies()[0]
    assert post(c, text_payload(1)).status_code == 200  # Meta retries the same webhook
    assert len(session.posts) == 1


def test_status_webhook_updates_delivery(svc):
    c, app, session = svc
    post(c, text_payload(1))
    wamid = app.state.store.list_outbound()[0]["wamid"]
    post(c, meta_payload(statuses=[{"id": wamid, "status": "delivered", "timestamp": "1766745100", "recipient_id": "919800000001"}]))
    assert app.state.store.list_outbound()[0]["status"] == "DELIVERED"


def test_free_allowance_end_to_end_queues_without_calling_meta(svc):
    c, app, session = svc
    for n in range(1, 6):
        post(c, text_payload(n, phone=f"91980000000{n}"))
    assert len(session.posts) == 3
    assert [r["status"] for r in app.state.store.list_inbound(S.QUEUED_STATUSES)] == ["QUEUED_DUE_TO_LIMIT"] * 2


def test_failed_send_is_recorded(svc):
    c, app, session = svc
    session.script = [err(400)]
    post(c, text_payload(1))
    assert app.state.store.get_inbound("wamid.API1")["status"] == "SEND_FAILED"


def test_malformed_and_oversized_bodies(svc):
    c, _, session = svc
    body = b"{not json"
    r = c.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": sign(body, FAKE_SECRET)})
    assert r.status_code == 200 and session.posts == []
    big = b"x" * 1_000_001
    assert c.post("/webhook/whatsapp", content=big, headers={"X-Hub-Signature-256": sign(big, FAKE_SECRET)}).status_code == 413


def test_admin_endpoints_need_the_token(svc):
    c, app, _ = svc
    assert c.get("/admin/usage").status_code == 401
    assert c.get("/admin/usage", headers={"X-Admin-Token": "wrong"}).status_code == 401
    assert c.post("/admin/recover").status_code == 401
    post(c, text_payload(1))
    snap = c.get("/admin/usage", headers=ADMIN).json()
    assert snap["usage"]["used"] == 1 and "919800000001" not in json.dumps(snap)  # no phone numbers
    assert c.post("/admin/recover", headers=ADMIN).status_code == 200
    assert c.post("/admin/alerts/run", headers=ADMIN).status_code == 200


def test_admin_disabled_when_no_token_is_configured(tmp_path):
    s = Settings(db_path=str(tmp_path / "x.db"), admin_token="")
    c = TestClient(create_app(s, WhatsAppClient(s, FakeSession()), lambda: BUNDLE))
    assert c.get("/admin/usage", headers={"X-Admin-Token": ""}).status_code == 401


# ---- admin helpers -----------------------------------------------------------
def test_set_policy_validates(svc):
    _, app, _ = svc
    st = app.state.store
    assert adm.set_policy(st, allowance="50", allow_paid=False) == {"allowance": 50, "allow_paid": False}
    with pytest.raises(ValueError):
        adm.set_policy(st, access_token="x")
    with pytest.raises(ValueError):
        adm.set_policy(st, allowance=-1)


def test_snapshot_and_export_hide_phone_numbers_and_text(svc):
    c, app, _ = svc
    post(c, text_payload(1, "cotton price akola"))
    snap = adm.snapshot(app.state.settings, app.state.store, datetime.now(timezone.utc))
    assert snap["connection"]["live"] and snap["farmers"]["total"] == 1 and snap["conversations"]
    blob = json.dumps(snap)
    assert "919800000001" not in blob and FAKE_TOKEN not in blob
    csv_plain = adm.export_logs_csv(app.state.store)
    assert "919800000001" not in csv_plain and "cotton price" not in csv_plain
    assert "cotton price" in adm.export_logs_csv(app.state.store, include_text=True)


def test_connection_status_never_exposes_secrets():
    s = Settings(access_token=FAKE_TOKEN, app_secret=FAKE_SECRET, verify_token="v", phone_number_id="1", live_send=True)
    assert FAKE_TOKEN not in json.dumps(adm.connection(s)) and FAKE_TOKEN not in json.dumps(s.public())
    assert adm.connection(Settings())["mode"].startswith("DRY RUN")


def test_erasing_a_farmer_removes_personal_data(svc):
    c, app, _ = svc
    post(c, text_payload(1))
    fid = app.state.store.list_farmers()[0]["id"]
    adm.erase_farmer(app.state.store, fid)
    assert app.state.store.get_farmer(fid) is None and app.state.store.get_inbound("wamid.API1")["text"] == ""


def test_dry_run_default_records_but_sends_nothing(tmp_path):
    s = Settings(verify_token="v", app_secret=FAKE_SECRET, db_path=str(tmp_path / "d.db"), phone_salt="s")
    c = TestClient(create_app(s, None, lambda: BUNDLE))  # no client given: DryRunClient because WA_LIVE_SEND is off
    assert post(c, text_payload(1)).status_code == 200
    app = c.app
    assert app.state.store.list_outbound()[0]["status"] == "DRY_RUN"
    assert adm.snapshot(s, app.state.store, datetime.now(timezone.utc))["usage"]["used"] == 0


# ---- the copy of api/ that the Databricks App deploys ---------------------------
def test_app_api_copy_matches_api():
    root = Path(__file__).resolve().parents[2]
    src, dst = root / "api", root / "app" / "api"
    assert dst.is_dir(), "run: python scripts/sync_api_to_app.py"
    files = sorted(p.relative_to(src) for p in src.rglob("*.py"))
    assert files == sorted(p.relative_to(dst) for p in dst.rglob("*.py"))
    stale = [str(f) for f in files if not filecmp.cmp(src / f, dst / f, shallow=False)]
    assert not stale, f"app/api is out of date for {stale}: run python scripts/sync_api_to_app.py"
