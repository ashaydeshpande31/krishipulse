"""The answers: every number must come from the data bundle, in English and Marathi. No network."""
import copy
import pandas as pd
import pytest
from kplib import finance
from kplib.data import load_bundle

from api.whatsapp import intelligence as I
from api.whatsapp.intelligence import IntelligenceService
from wa_helpers import NOW

BUNDLE = load_bundle()  # bundled demo CSVs (DATABRICKS_WAREHOUSE_ID is not set in tests)


@pytest.fixture
def svc(env):
    return IntelligenceService(env.store, lambda: BUNDLE)


@pytest.fixture
def farmer(env):
    f, _ = env.store.get_or_create_farmer("919800000001", "en", NOW)
    env.store.update_farmer(f["id"], consent_at="2026-12-01T00:00:00+00:00")  # skip the welcome text
    return env.store.get_farmer(f["id"])


def ask(svc, farmer, text, lang="en"):
    return svc.respond(farmer, text, lang, NOW)


def latest(crop, mandi):
    q = finance.latest_quotes(BUNDLE.prices, crop)
    return q[q["market"] == mandi].iloc[0]


def test_english_price_uses_data_and_labels_demo(svc, farmer):
    r = latest("Cotton", "Achalpur")
    out = ask(svc, farmer, "What is the cotton price in Achalpur today?")
    assert f"₹{r['modal_price']:,.0f}" in out and f"₹{r['min_price']:,.0f}" in out and f"₹{r['max_price']:,.0f}" in out
    assert "Achalpur" in out and "Price date" in out and "Source:" in out
    assert "Demo data (synthetic)" in out  # demo data is never presented as real


def test_marathi_question_from_the_brief_gets_marathi_answer(svc, farmer):
    r = latest("Cotton", "Achalpur")
    out = ask(svc, farmer, "आज अचलपूरमध्ये कापसाचा भाव किती आहे?", "mr")
    assert f"₹{r['modal_price']:,.0f}" in out and "अचलपूर" in out and "कापूस" in out
    assert "डेमो माहिती" in out and "स्रोत" in out


def test_asks_for_missing_crop_or_mandi_instead_of_guessing(svc, farmer):
    assert "Which crop" in ask(svc, farmer, "price today")
    assert "Which mandi" in ask(svc, farmer, "cotton price")
    # the crop named one message ago is remembered for a while, so only the mandi is missing now
    assert "कोणता बाजार" in ask(svc, farmer, "भाव किती", "mr")


def test_profile_defaults_fill_the_gaps(svc, env, farmer):
    env.store.update_farmer(farmer["id"], crops=["Cotton"], mandis=["Akola"])
    out = ask(svc, env.store.get_farmer(farmer["id"]), "price today")
    assert f"₹{latest('Cotton', 'Akola')['modal_price']:,.0f}" in out


def test_missing_data_is_said_plainly(env, farmer):
    b = copy.copy(BUNDLE)
    b.prices = BUNDLE.prices[BUNDLE.prices["market"] != "Washim"]
    out = ask(IntelligenceService(env.store, lambda: b), farmer, "cotton price in Washim")
    assert "do not have price data" in out and "₹" not in out


def test_compare_lists_mandis_without_costs(svc, farmer):
    out = ask(svc, farmer, "show nearby mandi prices for cotton")
    assert out.count("•") >= 4 and "not included" in out
    assert f"₹{latest('Cotton', 'Yavatmal')['modal_price']:,.0f}" in out


def test_best_mandi_says_costs_are_unknown(svc, farmer):
    out = ask(svc, farmer, "Which mandi offers the best cotton price today?")
    assert "Yavatmal" in out and "transport" in out.lower() and "Demo data" in out


def test_forecast_is_labelled_estimate_with_range_and_model(svc, farmer):
    out = ask(svc, farmer, "What is the expected cotton price for the next 7 days in Akola?")
    assert "NOT an actual price" in out and "In 7 days" in out and "In 14 days" in out
    assert "Model:" in out and "typical error" in out and "likely range" in out
    assert "Latest actual price" in out  # predictions and actual prices are kept apart


def test_forecast_with_too_little_history_refuses_to_guess(env, farmer):
    b = copy.copy(BUNDLE)
    b.prices = BUNDLE.prices[BUNDLE.prices["date"] >= BUNDLE.prices["date"].max() - pd.Timedelta(days=30)]
    out = ask(IntelligenceService(env.store, lambda: b), farmer, "cotton forecast akola")
    assert "Not enough price history" in out and "will not guess" in out and "In 7 days" not in out


def test_sell_needs_quantity_then_shows_scenarios_with_unknown_costs(svc, env, farmer):
    assert "How many quintals" in ask(svc, farmer, "sell today or wait cotton akola")
    assert "Quantity saved: 10 quintals" in ask(svc, farmer, "qty 10")
    farmer = env.store.get_farmer(farmer["id"])
    out = ask(svc, farmer, "sell today or wait cotton akola")
    today = latest("Cotton", "Akola")["modal_price"] * 10
    assert f"₹{today:,.0f}" in out and "Sell all after 7 days" in out and "50% today" in out
    assert "NOT deducted" in out and "not advice" in out
    assert "buy now" not in out.lower() and "you should sell" not in out.lower()


def test_sell_with_transport_deducts_only_what_was_given(svc, env, farmer):
    env.store.update_farmer(farmer["id"], quantity=10)
    farmer = env.store.get_farmer(farmer["id"])
    out = ask(svc, farmer, "sell today or wait cotton akola transport 100 40%")
    net_today = latest("Cotton", "Akola")["modal_price"] * 10 - 100 * 10
    assert f"₹{net_today:,.0f}" in out and "40% today" in out and "Other costs are unknown" in out


def test_arrivals_unavailable_is_stated(svc, farmer):
    out = ask(svc, farmer, "What is the arrival trend for tur in Akola?")
    assert "not available" in out and "quintals" not in out


def test_explain_changes_reports_numbers_only(svc, farmer):
    out = ask(svc, farmer, "Explain today's market changes for cotton")
    assert "cannot tell you why" in out and "%" in out


def test_welcome_once_then_normal(svc, env):
    f, _ = env.store.get_or_create_farmer("919800000009", "en", NOW)
    first = svc.respond(f, "cotton price in akola", "en", NOW)
    assert first.startswith("🌱 Welcome to KrishiPulse") and "STOP" in first and "Akola" in first
    again = svc.respond(env.store.get_farmer(f["id"]), "cotton price in akola", "en", NOW)
    assert "Welcome" not in again and env.store.get_farmer(f["id"])["consent_at"]


def test_menu_help_and_marathi_menu(svc, farmer):
    assert "Commands: MENU" in ask(svc, farmer, "help")
    assert "आदेश:" in ask(svc, farmer, "मदत", "mr")


def test_profile_setup_and_validation(svc, env, farmer):
    def now_farmer():  # the processor reloads the farmer for every message; do the same here
        return env.store.get_farmer(farmer["id"])
    assert "Saved: Cotton" in ask(svc, now_farmer(), "crop cotton")
    assert "Saved: Akola" in ask(svc, now_farmer(), "mandi akola")
    assert "जतन केले: अचलपूर" in ask(svc, now_farmer(), "बाजार अचलपूर", "mr")
    assert "I do not have data for that" in ask(svc, now_farmer(), "crop banana")
    assert "Please send a quantity" in ask(svc, now_farmer(), "qty abc")
    assert "Please send a quantity" in ask(svc, now_farmer(), "qty 99999999")
    prof = ask(svc, now_farmer(), "profile")
    assert "Cotton" in prof and "Akola" in prof and "Achalpur" in prof
    f = now_farmer()
    assert f["crops"] == ["Cotton"] and f["mandis"] == ["Akola", "Achalpur"]


def test_a_question_starting_with_mandi_is_not_a_profile_command(svc, farmer):
    out = ask(svc, farmer, "mandi prices for cotton")
    assert "Cotton" in out and "Saved" not in out


def test_language_command_toggles_and_sets(svc, env, farmer):
    assert "भाषा मराठी" in ask(svc, farmer, "language")
    assert env.store.get_farmer(farmer["id"])["language"] == "mr"
    assert "Language set to English" in ask(svc, env.store.get_farmer(farmer["id"]), "language english")
    assert env.store.get_farmer(farmer["id"])["language"] == "en"


def test_alert_rules_set_list_off(svc, env, farmer):
    assert "Alert saved" in ask(svc, farmer, "alert cotton akola below 5500")
    assert "सूचना जतन केली" in ask(svc, farmer, "सूचना सोयाबीन अमरावती वर 5000", "mr")
    rules = env.store.list_rules(farmer["id"])
    assert [(r["kind"], r["crop"], r["market"], r["threshold"]) for r in rules] == [
        ("below", "Cotton", "Akola", 5500.0), ("above", "Soyabean", "Amravati", 5000.0)]
    assert "Your alerts" in ask(svc, farmer, "alerts")
    assert "Format:" in ask(svc, farmer, "alert cotton below")
    assert "2 alert(s) turned off" in ask(svc, farmer, "alert off")
    assert env.store.list_rules(farmer["id"]) == []


def test_alert_limit_of_ten(svc, env, farmer):
    for i in range(10):
        assert "Alert saved" in ask(svc, farmer, f"alert cotton akola below {5000 + i}")
    assert "at most 10" in ask(svc, farmer, "alert cotton akola below 4000")


def test_summary_switch(svc, env, farmer):
    ask(svc, farmer, "summary on")
    assert env.store.get_farmer(farmer["id"])["daily_summary"] == 1
    ask(svc, farmer, "summary off")
    assert env.store.get_farmer(farmer["id"])["daily_summary"] == 0


def test_unknown_question_points_to_menu(svc, farmer):
    assert "Send MENU" in ask(svc, farmer, "what is the meaning of life")


def test_loader_failure_gives_honest_message_not_a_crash(env, farmer):
    def boom():
        raise RuntimeError("warehouse down")
    out = IntelligenceService(env.store, boom).respond(farmer, "cotton price akola", "en", NOW)
    assert "could not look that up" in out and "₹" not in out


def test_databricks_unavailable_falls_back_to_labelled_demo_data(monkeypatch):
    from kplib import data
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "abc123")
    monkeypatch.setattr(data, "_sql", lambda q: (_ for _ in ()).throw(ConnectionError("down")))
    b = data.load_bundle()
    assert b.source == "demo" and b.synthetic and any("Could not read Delta" in n for n in b.notes)


def test_bundle_is_cached_so_a_message_does_not_reload_data(env, farmer):
    calls = []
    clock = [0.0]
    svc = IntelligenceService(env.store, lambda: calls.append(1) or BUNDLE, ttl_s=600, clock=lambda: clock[0])
    ask(svc, farmer, "cotton price akola"); ask(svc, farmer, "cotton price amravati")
    assert len(calls) == 1
    clock[0] = 601
    ask(svc, farmer, "cotton price akola")
    assert len(calls) == 2


def test_reply_is_short_enough_for_whatsapp(svc, farmer):
    assert all(len(ask(svc, farmer, q)) <= I.MAX_REPLY for q in
               ("cotton forecast akola", "compare mandi cotton", "help", "profile"))
