"""Typos, follow-up answers, unknown places and a helpful fallback (rule-based; no AI model needed)."""
from kplib.data import load_bundle

from api.whatsapp.intelligence import IntelligenceService
from api.whatsapp.store import Store
from wa_helpers import NOW

BUNDLE = load_bundle()


def make(tmp_path):
    svc = IntelligenceService(Store(str(tmp_path / "u.db"), "salt"), lambda: BUNDLE)
    f, _ = svc.store.get_or_create_farmer("919800000001", "en", NOW)
    ask = lambda text: svc.respond(svc.store.get_farmer(f["id"]), text, "en", NOW)  # noqa: E731
    ask("hi")   # the welcome message goes first
    return svc, ask


def test_spelling_slip_in_the_crop_still_gets_a_price(tmp_path):
    _, ask = make(tmp_path)
    out = ask("Cotten price in akola")
    assert "Modal price" in out and "Cotton" in out
    assert "Modal price" in ask("cotton price akolla")


def test_unknown_place_is_named_and_real_mandis_are_listed(tmp_path):
    _, ask = make(tmp_path)
    out = ask("Cotton price in Nagpur")
    assert "Nagpur" in out and "Akola" in out and "Achalpur" in out and "Which crop" not in out


def test_crop_alone_after_a_question_shows_that_crop_in_the_mandis(tmp_path):
    _, ask = make(tmp_path)
    assert "Which crop" in ask("price")
    out = ask("Cotton")
    assert "did not understand" not in out and "could not match" not in out and "Cotton" in out


def test_mandi_then_crop_finishes_the_question(tmp_path):
    _, ask = make(tmp_path)
    assert "Which crop" in ask("price in akola")
    assert "Modal price" in ask("soybean")


def test_fallback_is_helpful_not_a_dead_end(tmp_path):
    _, ask = make(tmp_path)
    out = ask("blah blah something")
    assert "cotton price akola" in out and "MENU" in out


def test_ordinary_words_are_not_mistaken_for_places_or_crops(tmp_path):
    _, ask = make(tmp_path)
    for text in ("what is the price today", "which mandi is best in maharashtra"):
        assert "I do not have price data for" not in ask(text)


def test_memory_of_the_last_crop_expires_and_is_bounded(tmp_path):
    svc, ask = make(tmp_path)
    ask("cotton price akola")
    f = svc.store.get_farmer(next(iter(svc._ctx)))
    assert svc._recall(f)["crop"] == "Cotton"
    assert svc._recall(f, ttl_s=0) == {}
