"""Free-tier guardian: thresholds, exhaustion -> queue with NO send, paid messaging, window rules."""
import dataclasses
from datetime import datetime, timedelta, timezone

import pytest

from api.whatsapp import store as S
from api.whatsapp.guardian import billing_period, load_policy
from api.whatsapp.processor import TEXTS
from api.whatsapp.webhook import StatusUpdate
from wa_helpers import NOW, msg


def fill(env, n, start=1, now=NOW):
    """n different farmers each send one question; returns the inbound statuses."""
    return [env.proc.handle_inbound(msg(start + i, phone=f"9198000{start + i:05d}"), now) for i in range(n)]


# ---------------------------------------------------------------- usage tracking
def test_usage_numbers_come_from_verified_rows(env):
    fill(env, 3)
    env.proc.handle_status(StatusUpdate("wamid.OUT1", "delivered", NOW))
    u = env.guardian.usage(NOW)
    assert (u["allowance"], u["used"], u["remaining"], u["usage_pct"]) == (10, 3, 7, 30.0)
    assert (u["incoming"], u["delivered"], u["failed"], u["billable_estimate"], u["level"]) == (3, 1, 0, 0, "ok")
    assert u["estimated_cost"] is None  # no rate configured: cost is unknown, not zero


@pytest.mark.parametrize("sent,level", [(7, "ok"), (8, "warning"), (9, "high"), (10, "exhausted")])
def test_usage_level_follows_thresholds(env, sent, level):
    fill(env, sent)
    assert env.guardian.usage(NOW)["level"] == level


def test_thresholds_fire_once_each_at_80_90_and_100_percent(env):
    seen = []
    for i in range(10):
        env.proc.handle_inbound(msg(i + 1, phone=f"9198000{i:05d}"), NOW)
        seen.append(env.store.threshold_events("2026-12-01"))
    assert seen[6] == []                   # 7 of 10 = 70 %
    assert seen[7] == [80]                 # 8 of 10 = 80 %: internal warning
    assert seen[8] == [80, 90]             # 9 of 10 = 90 %: high-usage warning
    assert seen[9] == [80, 90, 100]        # 10 of 10: allowance exhausted
    assert env.guardian.check_thresholds(NOW) == []  # never recorded twice


def test_threshold_levels_are_configurable(make_env):
    e = make_env(allowance=20, warn_pct=50, high_pct=75, limit_pct=100)
    fill(e, 10)
    assert e.store.threshold_events("2026-12-01") == [50]
    fill(e, 5, start=11)
    assert e.store.threshold_events("2026-12-01") == [50, 75]


def test_threshold_warning_is_logged(env):
    import logging

    from kplib.log import get_logger
    msgs = []

    class H(logging.Handler):
        def emit(self, record):
            msgs.append(record.getMessage())

    get_logger().addHandler(h := H())
    try:
        fill(env, 8)
    finally:
        get_logger().removeHandler(h)
    assert any("warning" in m for m in msgs)


# ---------------------------------------------------------------- exhaustion: queue, no send
def test_exhausted_allowance_queues_the_question_and_makes_no_api_call(make_env):
    e = make_env(allowance=3)
    assert fill(e, 3) == [S.ANSWERED] * 3
    posts = len(e.session.posts)
    res = e.proc.handle_inbound(msg(50, phone="919811111111", text="आज सोयाबीनचा भाव"), NOW)
    assert res == S.QUEUED_LIMIT
    assert len(e.session.posts) == posts            # NO send attempted
    row = e.store.get_inbound("wamid.IN50")
    assert row["status"] == "QUEUED_DUE_TO_LIMIT"
    assert (row["text"], row["language"], row["received_at"]) == ("आज सोयाबीनचा भाव", "mr", row["received_at"])
    assert row["farmer_id"] == e.farmer("919811111111")["id"] and row["received_at"]
    assert len(e.store.list_outbound()) == 3        # nothing recorded as sent for the queued one


def test_many_queued_messages_never_cause_repeated_api_calls(make_env):
    e = make_env(allowance=2)
    fill(e, 2)
    posts = len(e.session.posts)
    statuses = [e.proc.handle_inbound(msg(100 + i, phone=f"9198111{i:05d}"), NOW) for i in range(15)]
    assert set(statuses) == {S.QUEUED_LIMIT}
    assert len(e.session.posts) == posts and e.session.gets == []
    assert len(e.store.list_inbound([S.QUEUED_LIMIT])) == 15  # none silently discarded


def test_queued_questions_are_listed_oldest_first(make_env):
    e = make_env(allowance=1)
    fill(e, 1)
    for i, age in enumerate((30, 20, 10)):
        e.proc.handle_inbound(msg(60 + i, phone=f"9198222{i:05d}", age_s=age), NOW)
    q = e.store.list_inbound(S.QUEUED_STATUSES)
    assert [r["received_at"] for r in q] == sorted(r["received_at"] for r in q)


def test_zero_allowance_blocks_everything(make_env):
    e = make_env(allowance=0)
    assert e.proc.handle_inbound(msg(1), NOW) == S.QUEUED_LIMIT and e.session.posts == []


def test_limit_notice_is_off_by_default(make_env):
    e = make_env(allowance=1)
    fill(e, 1)
    posts = len(e.session.posts)
    e.proc.handle_inbound(msg(9, phone="919811111111"), NOW)
    assert len(e.session.posts) == posts and not any("free messaging" in (b or "") for b in e.session.bodies())


def test_limit_notice_when_enabled_is_sent_once_per_farmer_per_period_in_the_farmers_language(make_env):
    e = make_env(allowance=1, limit_notice=True)
    fill(e, 1)
    e.proc.handle_inbound(msg(9, phone="919811111111", text="आज कापसाचा भाव"), NOW)
    e.proc.handle_inbound(msg(10, phone="919811111111", text="कापूस भाव"), NOW)
    notices = [b for b in e.session.bodies() if b and "🌱" in b]
    assert notices == [TEXTS["limit_notice"]["mr"]]
    assert e.store.get_inbound("wamid.IN9")["status"] == S.QUEUED_LIMIT  # still queued, not answered


def test_english_limit_notice_text_matches_the_specified_wording(make_env):
    e = make_env(allowance=1, limit_notice=True)
    fill(e, 1)
    e.proc.handle_inbound(msg(9, phone="919811111111", text="cotton price"), NOW)
    assert e.session.bodies()[-1].startswith("🌱 KrishiPulse has temporarily reached its free messaging allowance.")


def test_allowance_recalculates_in_the_next_billing_period(make_env):
    e = make_env(allowance=2)
    fill(e, 2)
    assert e.proc.handle_inbound(msg(30, phone="919833333333"), NOW) == S.QUEUED_LIMIT
    jan = datetime(2027, 1, 2, 9, 0, tzinfo=timezone.utc)
    u = e.guardian.usage(jan)
    assert (u["period"], u["used"], u["remaining"], u["level"]) == ("2027-01-01", 0, 2, "ok")
    fresh = dataclasses.replace(msg(31, phone="919844444444"), timestamp=jan)
    assert e.proc.handle_inbound(fresh, jan) == S.ANSWERED


# ---------------------------------------------------------------- paid messaging switch
def test_paid_messaging_is_off_by_default(env):
    p = env.guardian.policy()
    assert p.allow_paid is False and p.limit_notice is False and p.auto_queue is True


def test_with_paid_messaging_enabled_sending_continues_and_is_marked_billable(make_env):
    e = make_env(allowance=2, allow_paid=True)
    assert fill(e, 4) == [S.ANSWERED] * 4
    u = e.guardian.usage(NOW)
    assert (u["used"], u["billable_estimate"], u["level"]) == (4, 2, "exhausted")
    assert [o["billable"] for o in e.store.list_outbound()] == [0, 0, 1, 1]


def test_estimated_cost_uses_only_the_configured_rate(make_env):
    e = make_env(allowance=1, allow_paid=True, rates={"billable": 0.5})
    fill(e, 3)
    assert e.guardian.usage(NOW)["estimated_cost"] == 1.0  # 2 billable x 0.5


def test_admin_can_flip_paid_messaging_at_runtime(make_env):
    e = make_env(allowance=1)
    fill(e, 1)
    assert e.proc.handle_inbound(msg(5, phone="919855555555"), NOW) == S.QUEUED_LIMIT
    e.store.set_setting("allow_paid", True)
    assert e.proc.handle_inbound(msg(6, phone="919866666666"), NOW) == S.ANSWERED
    e.store.set_setting("allow_paid", False)
    assert e.proc.handle_inbound(msg(7, phone="919877777777"), NOW) == S.QUEUED_LIMIT


def test_admin_can_lower_the_allowance_at_runtime(env):
    fill(env, 3)
    env.store.set_setting("allowance", 3)
    assert env.guardian.usage(NOW)["level"] == "exhausted"
    assert env.proc.handle_inbound(msg(9, phone="919888888888"), NOW) == S.QUEUED_LIMIT


# ---------------------------------------------------------------- customer-service window
def test_message_outside_the_24h_window_is_queued_and_not_sent_when_paid_is_off(env):
    old = msg(1, age_s=30 * 3600)  # a delayed webhook for a message older than 24 hours
    assert env.proc.handle_inbound(old, NOW) == S.QUEUED_WINDOW
    assert env.session.posts == []
    assert env.store.get_inbound("wamid.IN1")["status"] == "QUEUED_OUTSIDE_WINDOW"


def test_outside_window_with_paid_enabled_but_no_template_is_still_not_sent(make_env):
    e = make_env(allow_paid=True, template_name="")
    assert e.proc.handle_inbound(msg(1, age_s=30 * 3600), NOW) == S.QUEUED_WINDOW and e.session.posts == []


def test_outside_window_with_paid_and_template_sends_a_template_marked_billable(make_env):
    e = make_env(allow_paid=True, template_name="kp_reply", template_lang="mr")
    assert e.proc.handle_inbound(msg(1, age_s=30 * 3600), NOW) == S.ANSWERED
    sent = e.session.posts[0]["json"]
    assert sent["type"] == "template" and sent["template"]["name"] == "kp_reply"
    assert e.store.list_outbound()[0]["billable"] == 1


def test_inside_the_window_a_free_form_reply_is_sent(env):
    assert env.proc.handle_inbound(msg(1, age_s=23 * 3600), NOW) == S.ANSWERED
    assert env.session.posts[0]["json"]["type"] == "text"


def test_window_boundary(env):
    f, _ = env.store.get_or_create_farmer("919800000001", "en", NOW)
    inside = {**f, "last_inbound_at": (NOW - timedelta(hours=23, minutes=59)).isoformat()}
    outside = {**f, "last_inbound_at": (NOW - timedelta(hours=24, minutes=1)).isoformat()}
    assert env.guardian.window_open(inside, NOW) and not env.guardian.window_open(outside, NOW)
    assert not env.guardian.window_open({**f, "last_inbound_at": None}, NOW)


# ---------------------------------------------------------------- period and policy maths
@pytest.mark.parametrize("now,reset,start,end", [
    (datetime(2026, 12, 26, tzinfo=timezone.utc), 1, "2026-12-01", "2027-01-01"),
    (datetime(2026, 12, 26, tzinfo=timezone.utc), 15, "2026-12-15", "2027-01-15"),
    (datetime(2027, 1, 10, tzinfo=timezone.utc), 15, "2026-12-15", "2027-01-15"),
    (datetime(2026, 3, 1, tzinfo=timezone.utc), 1, "2026-03-01", "2026-04-01"),
])
def test_billing_period_boundaries(now, reset, start, end):
    s, e, label = billing_period(now, reset)
    assert (s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d"), label) == (start, end, start)


def test_policy_clamps_unsafe_runtime_values(env):
    env.store.set_setting("reset_day", 99)
    env.store.set_setting("allowance", -5)
    p = load_policy(env.settings, env.store)
    assert p.reset_day == 28 and p.allowance == 0
