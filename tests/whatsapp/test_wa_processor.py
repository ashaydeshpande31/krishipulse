"""Processor behaviour: duplicates, opt-out, send failures with retry, delivery status. Meta is mocked."""
import logging
from datetime import timedelta

from api.whatsapp import store as S
from api.whatsapp.client import DryRunClient, make_client
from api.whatsapp.config import Settings
from api.whatsapp.processor import ANSWERED_DRY, IGNORED, Processor
from api.whatsapp.webhook import StatusUpdate, parse_payload
from kplib.log import get_logger
from wa_helpers import FAKE_TOKEN, NOW, err, meta_payload, msg, ok, raw_text


# ---------------------------------------------------------------- happy path and duplicates
def test_one_message_gets_one_reply_and_is_recorded(env):
    assert env.proc.handle_inbound(msg(1), NOW) == S.ANSWERED
    assert env.session.bodies() == ["ANSWER:cotton price"]
    out = env.store.list_outbound()[0]
    assert (out["status"], out["in_reply_to"], out["wamid"]) == (S.SENT, "wamid.IN1", "wamid.OUT1")
    assert env.store.get_inbound("wamid.IN1")["status"] == S.ANSWERED


def test_duplicate_webhook_is_ignored_and_not_answered_twice(env):
    assert env.proc.handle_inbound(msg(1), NOW) == S.ANSWERED
    for _ in range(3):  # Meta retries the same delivery
        assert env.proc.handle_inbound(msg(1), NOW + timedelta(seconds=30)) == S.DUPLICATE
    assert len(env.session.posts) == 1
    assert len(env.store.list_outbound()) == 1 and len(env.answers) == 1
    assert len(env.store.list_inbound()) == 1


def test_duplicate_inside_one_batch_is_answered_once(env):
    raw = raw_text("wamid.IN9", "919800000001", "tur price", ts=int(NOW.timestamp()) - 5)
    batch = parse_payload(meta_payload([raw, raw]))
    assert [r[1] for r in env.proc.handle_batch(batch, NOW)] == [S.ANSWERED, S.DUPLICATE]
    assert len(env.session.posts) == 1


def test_second_reply_to_same_message_is_blocked_by_the_database(env):
    env.proc.handle_inbound(msg(1), NOW)
    again = env.store.create_outbound(env.farmer()["id"], "reply", "x", {}, "service", S.PENDING, NOW, "wamid.IN1")
    assert again is None


def test_message_for_another_phone_number_id_is_ignored(env):
    assert env.proc.handle_inbound(msg(1, phone_number_id="9999"), NOW) == IGNORED
    assert env.session.posts == [] and env.store.list_farmers() == []


def test_rate_limit_stores_but_does_not_answer(make_env):
    e = make_env(rate_limit_per_min=2)
    res = [e.proc.handle_inbound(msg(i), NOW) for i in range(1, 5)]
    assert res == [S.ANSWERED, S.ANSWERED, S.RATE_LIMITED, S.RATE_LIMITED]
    assert len(e.session.posts) == 2 and len(e.store.list_inbound()) == 4


# ---------------------------------------------------------------- opt-out
def test_stop_opts_the_farmer_out_and_sends_one_confirmation(env):
    assert env.proc.handle_inbound(msg(1, text="STOP"), NOW) == S.OPTED_OUT
    assert env.farmer()["opted_out"] == 1
    assert len(env.session.posts) == 1 and "unsubscribed" in env.session.bodies()[0]
    assert env.answers == []  # the question pipeline was never called


def test_messages_after_stop_get_no_reply(env):
    env.proc.handle_inbound(msg(1, text="stop"), NOW)
    posts = len(env.session.posts)
    assert env.proc.handle_inbound(msg(2, text="cotton price in Akola"), NOW) == S.OPTED_OUT
    assert len(env.session.posts) == posts and env.answers == []
    assert env.store.get_inbound("wamid.IN2")["status"] == S.OPTED_OUT


def test_marathi_stop_word_and_marathi_confirmation(env):
    assert env.proc.handle_inbound(msg(1, text="थांबा"), NOW) == S.OPTED_OUT
    assert env.farmer()["opted_out"] == 1 and env.farmer()["language"] == "mr"
    assert "नोंदणी रद्द" in env.session.bodies()[0]


def test_start_resubscribes(env):
    env.proc.handle_inbound(msg(1, text="STOP"), NOW)
    assert env.proc.handle_inbound(msg(2, text="START"), NOW) == S.ANSWERED
    assert env.farmer()["opted_out"] == 0
    assert env.proc.handle_inbound(msg(3, text="tur price"), NOW) == S.ANSWERED


def test_opt_out_is_honoured_even_when_nothing_can_be_sent(make_env):
    e = make_env(allowance=0)  # allowance exhausted from the start, paid messaging off
    assert e.proc.handle_inbound(msg(1, text="STOP"), NOW) == S.OPTED_OUT
    assert e.farmer()["opted_out"] == 1 and e.session.posts == []


# ---------------------------------------------------------------- send failures and retry
def test_transient_5xx_is_retried_with_exponential_backoff_then_succeeds(env):
    env.session.script = [err(503), err(503), ok("wamid.OK")]
    assert env.proc.handle_inbound(msg(1), NOW) == S.ANSWERED
    assert len(env.session.posts) == 3
    assert env.sleeps == [1.0, 2.0]
    out = env.store.list_outbound()[0]
    assert (out["status"], out["attempts"], out["wamid"]) == (S.SENT, 3, "wamid.OK")


def test_timeouts_are_retried_then_the_failure_is_recorded_honestly(env):
    env.session.script = [TimeoutError(), TimeoutError(), TimeoutError()]
    assert env.proc.handle_inbound(msg(1), NOW) == S.SEND_FAILED
    assert len(env.session.posts) == 3 and env.sleeps == [1.0, 2.0]
    out, inb = env.store.list_outbound()[0], env.store.get_inbound("wamid.IN1")
    assert out["status"] == S.FAILED and out["wamid"] is None and "TimeoutError" in out["error"]
    assert inb["status"] == S.SEND_FAILED and inb["retries"] == 3
    assert env.guardian.usage(NOW)["used"] == 0  # a failed send is never counted as delivered or used


def test_client_errors_are_not_retried(env):
    env.session.script = [err(400, 100, "Invalid parameter")]
    assert env.proc.handle_inbound(msg(1), NOW) == S.SEND_FAILED
    assert len(env.session.posts) == 1 and env.sleeps == []
    assert "Invalid parameter" in env.store.get_inbound("wamid.IN1")["error"]


def test_429_honours_retry_after(env):
    env.session.script = [err(429, headers={"Retry-After": "5"}), ok("wamid.OK")]
    assert env.proc.handle_inbound(msg(1), NOW) == S.ANSWERED
    assert env.sleeps == [5.0]


def test_retries_are_bounded_by_max_retries(make_env):
    e = make_env(max_retries=2)
    e.session.script = [err(500)] * 10
    assert e.proc.handle_inbound(msg(1), NOW) == S.SEND_FAILED
    assert len(e.session.posts) == 2


def test_failed_reply_does_not_block_the_next_message(env):
    env.session.script = [err(400)]
    assert env.proc.handle_inbound(msg(1), NOW) == S.SEND_FAILED
    assert env.proc.handle_inbound(msg(2), NOW) == S.ANSWERED


def test_access_token_is_sent_only_in_the_header_and_never_logged(env):
    records = []

    class H(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage() + repr(getattr(record, "ctx", "")))

    get_logger().addHandler(h := H())
    try:
        env.session.script = [err(500), err(401, 190, "bad token")]
        env.proc.handle_inbound(msg(1), NOW)
    finally:
        get_logger().removeHandler(h)
    assert env.session.posts[0]["headers"]["Authorization"] == f"Bearer {FAKE_TOKEN}"
    assert records and not any(FAKE_TOKEN in r or "919800000001" in r for r in records)
    assert FAKE_TOKEN not in str(env.settings.public()) and env.settings.public()["access_token"] == "set"


# ---------------------------------------------------------------- delivery status tracking
def test_delivery_status_moves_forward_and_repeats_are_harmless(env):
    env.proc.handle_inbound(msg(1), NOW)
    t = NOW + timedelta(seconds=5)
    assert env.proc.handle_status(StatusUpdate("wamid.OUT1", "delivered", t))
    assert not env.proc.handle_status(StatusUpdate("wamid.OUT1", "delivered", t))
    assert env.proc.handle_status(StatusUpdate("wamid.OUT1", "read", t))
    assert not env.proc.handle_status(StatusUpdate("wamid.OUT1", "delivered", t))  # out of order
    assert env.store.list_outbound()[0]["status"] == S.READ


def test_failed_status_webhook_is_recorded_and_stops_counting_as_used(env):
    env.proc.handle_inbound(msg(1), NOW)
    assert env.guardian.usage(NOW)["used"] == 1
    env.proc.handle_status(StatusUpdate("wamid.OUT1", "failed", NOW, "131047 Re-engagement"))
    u = env.guardian.usage(NOW)
    assert (u["used"], u["failed"]) == (0, 1)
    assert env.store.list_outbound()[0]["status"] == S.FAILED


def test_status_for_unknown_message_is_ignored(env):
    assert not env.proc.handle_status(StatusUpdate("wamid.NOPE", "delivered", NOW))


# ---------------------------------------------------------------- dry run and voice
def test_dry_run_never_claims_a_message_was_sent(tmp_path):
    s = Settings(live_send=False, db_path=str(tmp_path / "d.db"), access_token=FAKE_TOKEN)
    assert isinstance(make_client(s), DryRunClient)
    store = S.Store(s.db_path, s.phone_salt)
    proc = Processor(s, store, make_client(s), lambda *a: "reply")
    assert proc.handle_inbound(msg(1), NOW) == ANSWERED_DRY
    out = store.list_outbound()[0]
    assert out["status"] == S.DRY_RUN and out["wamid"] is None
    assert store.period_stats(NOW - timedelta(days=1), NOW + timedelta(days=1))["counted"] == 0


def test_voice_note_without_stt_gets_a_please_type_reply(env):
    assert env.proc.handle_inbound(msg(1, type="audio", text="", media_id="M1"), NOW) == S.ANSWERED
    assert "type your question" in env.session.bodies()[0] and env.answers == []


def test_voice_note_is_transcribed_when_a_provider_is_configured(env):
    class Stt:
        available = True

        def transcribe(self, audio, mime, language=None):
            return "आज सोयाबीनचा भाव"

    env.client.download_media = lambda media_id: (b"ogg", "audio/ogg")
    env.proc.stt = Stt()
    assert env.proc.handle_inbound(msg(1, type="audio", text="", media_id="M1"), NOW) == S.ANSWERED
    assert env.answers == ["आज सोयाबीनचा भाव"] and env.farmer()["language"] == "mr"


