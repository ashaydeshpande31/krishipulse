"""Webhook verification, signature check and payload parsing (Meta is mocked; no network)."""
import hashlib
import hmac
import json

import pytest

from api.whatsapp import webhook as W
from wa_helpers import FAKE_SECRET, meta_payload, raw_text


# ---------------------------------------------------------------- verification handshake
def test_verification_echoes_challenge_for_correct_token():
    params = {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "1158201444"}
    assert W.verify_challenge(params, "verify-me") == "1158201444"


@pytest.mark.parametrize("params", [
    {"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"},
    {"hub.mode": "unsubscribe", "hub.verify_token": "verify-me", "hub.challenge": "1"},
    {"hub.mode": "subscribe", "hub.verify_token": "verify-me"},
    {"hub.verify_token": "verify-me", "hub.challenge": "1"},
    {},
])
def test_verification_rejects_bad_requests(params):
    assert W.verify_challenge(params, "verify-me") is None


def test_verification_fails_closed_when_no_token_is_configured():
    assert W.verify_challenge({"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"}, "") is None


# ---------------------------------------------------------------- signature
def _expected(body: bytes, secret=FAKE_SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_valid_signature_is_accepted():
    body = json.dumps(meta_payload()).encode()
    assert W.verify_signature(body, _expected(body), FAKE_SECRET)


def test_tampered_body_is_rejected():
    body = json.dumps(meta_payload([raw_text("w1", "919800000001", "hi")])).encode()
    assert not W.verify_signature(body + b" ", _expected(body), FAKE_SECRET)


def test_signature_from_another_secret_is_rejected():
    body = b"{}"
    assert not W.verify_signature(body, _expected(body, "other-secret"), FAKE_SECRET)


@pytest.mark.parametrize("header", [None, "", "sha256=", "md5=abc", "abc", "sha256=zz"])
def test_missing_or_malformed_signature_header_is_rejected(header):
    assert not W.verify_signature(b"{}", header, FAKE_SECRET)


def test_signature_is_rejected_when_no_secret_is_configured():
    body = b"{}"
    assert not W.verify_signature(body, _expected(body, ""), "")


# ---------------------------------------------------------------- parsing
def test_parses_english_text_message():
    b = W.parse_payload(meta_payload([raw_text("wamid.A", "919800000001", "Cotton price in Achalpur?")]))
    assert len(b.messages) == 1
    m = b.messages[0]
    assert (m.wamid, m.phone, m.type, m.text, m.phone_number_id) == (
        "wamid.A", "919800000001", "text", "Cotton price in Achalpur?", "1000")
    assert m.timestamp.tzinfo is not None


def test_parses_marathi_text_unchanged():
    q = "आज अचलपूरमध्ये कापसाचा भाव किती आहे?"
    assert W.parse_payload(meta_payload([raw_text("wamid.B", "919800000001", q)])).messages[0].text == q


def test_parses_button_and_list_replies():
    button = {"id": "wamid.C", "from": "919800000001", "timestamp": "1766745000", "type": "interactive",
              "interactive": {"type": "button_reply", "button_reply": {"id": "LANG_MR", "title": "मराठी"}}}
    row = {"id": "wamid.D", "from": "919800000001", "timestamp": "1766745000", "type": "interactive",
           "interactive": {"type": "list_reply", "list_reply": {"id": "CROP_COTTON", "title": "Cotton"}}}
    m1, m2 = W.parse_payload(meta_payload([button, row])).messages
    assert (m1.type, m1.reply_id, m1.text) == ("interactive", "LANG_MR", "मराठी")
    assert (m2.reply_id, m2.text) == ("CROP_COTTON", "Cotton")


def test_parses_voice_note_as_audio_with_media_id():
    audio = {"id": "wamid.E", "from": "919800000001", "timestamp": "1766745000", "type": "audio",
             "audio": {"id": "MEDIA42", "mime_type": "audio/ogg; codecs=opus"}}
    m = W.parse_payload(meta_payload([audio])).messages[0]
    assert (m.type, m.media_id, m.text) == ("audio", "MEDIA42", "")


def test_unsupported_type_is_parsed_as_other():
    image = {"id": "wamid.F", "from": "919800000001", "timestamp": "1766745000", "type": "image", "image": {"id": "x"}}
    assert W.parse_payload(meta_payload([image])).messages[0].type == "other"


def test_parses_delivery_statuses_including_failure_reason():
    sts = [{"id": "wamid.OUT1", "status": "delivered", "timestamp": "1766745100", "recipient_id": "919800000001"},
           {"id": "wamid.OUT2", "status": "failed", "timestamp": "1766745100", "recipient_id": "919800000001",
            "errors": [{"code": 131047, "title": "Re-engagement message"}]}]
    b = W.parse_payload(meta_payload(statuses=sts))
    assert [(s.wamid, s.status) for s in b.statuses] == [("wamid.OUT1", "delivered"), ("wamid.OUT2", "failed")]
    assert "131047" in b.statuses[1].error and b.messages == []


@pytest.mark.parametrize("data", [None, [], "text", 5, {}, {"object": "page"},
                                  {"object": "whatsapp_business_account", "entry": None},
                                  {"object": "whatsapp_business_account", "entry": [None, 3, {"changes": [None]}]},
                                  {"object": "whatsapp_business_account",
                                   "entry": [{"changes": [{"value": {"messages": ["x", None]}}]}]}])
def test_malformed_payloads_never_raise(data):
    b = W.parse_payload(data)
    assert b.messages == [] and b.statuses == []


@pytest.mark.parametrize("bad", [{"from": "98", "id": "w"}, {"from": "+91 98000", "id": "w"},
                                 {"from": "9198000000012345678", "id": "w"}, {"from": "919800000001", "id": ""},
                                 {"from": "<script>", "id": "w"}])
def test_messages_with_invalid_phone_or_id_are_dropped(bad):
    raw = {"timestamp": "1766745000", "type": "text", "text": {"body": "hi"}, **bad}
    assert W.parse_payload(meta_payload([raw])).messages == []


def test_text_is_sanitised_and_length_limited():
    body = "ab\x00c\x07d" + "x" * 5000
    t = W.parse_payload(meta_payload([raw_text("w", "919800000001", body)])).messages[0].text
    assert "\x00" not in t and "\x07" not in t and len(t) == W.MAX_TEXT


def test_unknown_status_values_are_ignored():
    sts = [{"id": "w1", "status": "weird", "timestamp": "1"}, {"status": "sent"}]
    assert W.parse_payload(meta_payload(statuses=sts)).statuses == []


def test_batch_with_several_messages_keeps_all():
    msgs = [raw_text(f"w{i}", "919800000001", f"q{i}") for i in range(3)]
    assert [m.text for m in W.parse_payload(meta_payload(msgs)).messages] == ["q0", "q1", "q2"]
