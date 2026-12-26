"""Queue recovery, alerts and summaries with the mocked Meta API. Nothing real is sent."""
from datetime import timedelta

import pytest
from kplib.data import load_bundle

from api.whatsapp import admin as adm
from api.whatsapp import store as S
from api.whatsapp.intelligence import IntelligenceService
from api.whatsapp.proactive import send_alerts, send_summaries
from api.whatsapp.recovery import recover_queue
from wa_helpers import NOW, err, msg

BUNDLE = load_bundle()


def fill(env, n_msgs, phone="919800000001", start=1):
    return [env.proc.handle_inbound(msg(start + i, phone=phone, text=f"cotton price {i}"), NOW) for i in range(n_msgs)]


def recover(env, now=NOW):
    return recover_queue(env.proc, env._respond, now, sleeper=lambda s: None)


@pytest.fixture
def full(make_env):
    """Allowance 2, three questions: two answered, the third saved as QUEUED_DUE_TO_LIMIT."""
    env = make_env(allowance=2)
    assert fill(env, 3) == ["ANSWERED", "ANSWERED", S.QUEUED_LIMIT]
    return env


def test_exhausted_allowance_makes_no_api_call_and_saves_the_question(full):
    assert len(full.session.posts) == 2
    q = full.store.get_inbound("wamid.IN3")
    assert q["status"] == "QUEUED_DUE_TO_LIMIT" and q["text"] == "cotton price 2"


def test_recovery_while_still_exhausted_sends_nothing(full):
    before = len(full.session.posts)
    out = recover(full)
    assert out["stopped_at_limit"] and out["answered"] == 0 and len(full.session.posts) == before
    assert full.store.get_inbound("wamid.IN3")["status"] == "QUEUED_DUE_TO_LIMIT"


def test_recovery_after_allowance_is_raised_answers_once(full):
    adm.set_policy(full.store, allowance=10)
    assert recover(full)["answered"] == 1
    assert full.store.get_inbound("wamid.IN3")["status"] == "ANSWERED"
    assert len(full.session.posts) == 3
    assert recover(full)["answered"] == 0 and len(full.session.posts) == 3  # never a second reply


def test_recovery_goes_oldest_first(make_env):
    env = make_env(allowance=1)
    fill(env, 1, "919800000001", 1)
    fill(env, 1, "919800000002", 2)  # farmer B, queued
    fill(env, 1, "919800000003", 3)  # farmer C, queued
    adm.set_policy(env.store, allowance=2)  # room for exactly one more
    assert recover(env)["answered"] == 1
    assert env.store.get_inbound("wamid.IN2")["status"] == "ANSWERED"
    assert env.store.get_inbound("wamid.IN3")["status"] == "QUEUED_DUE_TO_LIMIT"


def test_new_period_does_not_make_old_questions_answerable(full):
    """A month later the allowance is free again, but the 24-hour window is long closed."""
    later = NOW + timedelta(days=40)
    full.settings.queue_max_age_hours = 24 * 60  # keep it from expiring so we test the window rule
    out = recover(full, later)
    assert out["kept_outside_window"] == 1 and out["answered"] == 0 and len(full.session.posts) == 2
    assert full.store.get_inbound("wamid.IN3")["status"] == "QUEUED_DUE_TO_LIMIT"


def test_paid_template_path_needs_admin_choice_and_template(full):
    full.settings.template_name = "price_update"
    adm.set_policy(full.store, allow_paid=True)
    later = NOW + timedelta(hours=30)
    full.settings.queue_max_age_hours = 72
    assert recover(full, later)["answered"] == 1
    sent = full.session.posts[-1]["json"]
    assert sent["type"] == "template" and sent["template"]["name"] == "price_update"
    assert full.store.list_outbound(farmer=full.farmer()["id"])[-1]["billable"] == 1


def test_old_questions_expire(full):
    out = recover(full, NOW + timedelta(hours=100))
    assert out["expired"] == 1 and full.store.get_inbound("wamid.IN3")["status"] == "EXPIRED"


def test_older_question_is_superseded_when_farmer_asked_again(make_env):
    env = make_env(allowance=1)
    fill(env, 2)  # second is queued
    adm.set_policy(env.store, allowance=5)
    env.proc.handle_inbound(msg(9, text="cotton price akola"), NOW + timedelta(seconds=30))  # answered, newer
    out = recover(env, NOW + timedelta(seconds=60))
    assert out["superseded"] == 1 and env.store.get_inbound("wamid.IN2")["status"] == "SUPERSEDED"


def test_opted_out_farmer_is_never_answered_from_the_queue(full):
    full.store.update_farmer(full.farmer()["id"], opted_out=1)
    adm.set_policy(full.store, allowance=10)
    recover(full)
    assert full.store.get_inbound("wamid.IN3")["status"] == "OPTED_OUT" and len(full.session.posts) == 2


def test_auto_queue_off_skips_recovery(full):
    adm.set_policy(full.store, allowance=10, auto_queue=False)
    assert recover(full)["skipped"] and len(full.session.posts) == 2


def test_failed_send_during_recovery_is_recorded_not_claimed_delivered(full):
    adm.set_policy(full.store, allowance=10)
    full.session.script = [err(400)]
    recover(full)
    assert full.store.get_inbound("wamid.IN3")["status"] == "SEND_FAILED"
    assert full.store.list_outbound([S.FAILED])


def test_admin_retry_requeues_failed_and_never_sends_by_itself(full):
    adm.set_policy(full.store, allowance=10)
    full.session.script = [err(400)]
    recover(full)
    out_id = full.store.list_outbound([S.FAILED])[0]["id"]
    posts = len(full.session.posts)
    assert adm.retry_failed(full.store, out_id)
    assert len(full.session.posts) == posts and full.store.get_inbound("wamid.IN3")["status"] == "QUEUED_DUE_TO_LIMIT"
    assert recover(full)["answered"] == 1


def test_admin_cancel(full):
    assert adm.cancel_queued(full.store, "wamid.IN3") and not adm.cancel_queued(full.store, "wamid.IN1")
    adm.set_policy(full.store, allowance=10)
    assert recover(full)["answered"] == 0


# ---- alerts and summaries -------------------------------------------------
@pytest.fixture
def alert_env(make_env):
    env = make_env(allowance=50)
    env.proc.handle_inbound(msg(1, text="hello"), NOW)  # farmer exists and the 24h window is open
    f = env.farmer()
    env.store.add_rule(f["id"], "below", "Soyabean", "Akola", 99999.0, NOW)  # always true on the demo data
    return env


def test_alert_sent_once_per_data_day(alert_env):
    before = len(alert_env.session.posts)
    assert send_alerts(alert_env.proc, BUNDLE, NOW)["sent"] == 1
    assert send_alerts(alert_env.proc, BUNDLE, NOW)["sent"] == 0
    assert len(alert_env.session.posts) == before + 1
    assert "Demo data (synthetic)" in alert_env.session.bodies()[-1]


def test_alert_not_sent_outside_window_and_stays_eligible(alert_env):
    late = NOW + timedelta(hours=30)
    out = send_alerts(alert_env.proc, BUNDLE, late)
    assert out["sent"] == 0 and out["skipped_not_free"] == 1
    assert send_alerts(alert_env.proc, BUNDLE, NOW + timedelta(hours=1))["sent"] == 1  # window open again: not lost


def test_alert_not_sent_when_allowance_exhausted(alert_env):
    adm.set_policy(alert_env.store, allowance=1)
    before = len(alert_env.session.posts)
    out = send_alerts(alert_env.proc, BUNDLE, NOW)
    assert out["sent"] == 0 and len(alert_env.session.posts) == before


def test_alert_daily_cap(alert_env):
    f = alert_env.farmer()
    alert_env.settings.max_proactive_per_day = 1
    alert_env.store.add_rule(f["id"], "below", "Cotton", "Akola", 99999.0, NOW)
    assert send_alerts(alert_env.proc, BUNDLE, NOW)["sent"] == 1
    assert send_alerts(alert_env.proc, BUNDLE, NOW)["sent"] == 0


def test_failed_alert_is_retried_later(alert_env):
    alert_env.session.script = [err(400)]
    assert send_alerts(alert_env.proc, BUNDLE, NOW)["failed"] == 1
    assert send_alerts(alert_env.proc, BUNDLE, NOW)["sent"] == 1


def test_no_alert_for_opted_out_farmer(alert_env):
    alert_env.store.update_farmer(alert_env.farmer()["id"], opted_out=1)
    before = len(alert_env.session.posts)
    assert send_alerts(alert_env.proc, BUNDLE, NOW)["sent"] == 0 and len(alert_env.session.posts) == before


def test_condition_not_met_sends_nothing(alert_env):
    alert_env.store.deactivate_rules(alert_env.farmer()["id"])
    alert_env.store.add_rule(alert_env.farmer()["id"], "below", "Soyabean", "Akola", 1.0, NOW)
    assert send_alerts(alert_env.proc, BUNDLE, NOW)["sent"] == 0


def test_daily_summary_only_when_asked_and_once_a_day(alert_env):
    assert send_summaries(alert_env.proc, BUNDLE, NOW)["sent"] == 0  # farmer never asked
    alert_env.store.update_farmer(alert_env.farmer()["id"], daily_summary=1, crops=["Cotton"])
    assert send_summaries(alert_env.proc, BUNDLE, NOW)["sent"] == 1
    assert send_summaries(alert_env.proc, BUNDLE, NOW)["sent"] == 0
    assert "market summary" in alert_env.session.bodies()[-1]
