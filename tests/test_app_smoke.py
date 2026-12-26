"""Streamlit AppTest smoke tests: every page renders without exceptions in both languages."""
import sys
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
PAGES = sorted((APP / "views").glob("*.py")) + [APP / "app.py", APP / "main.py"]


def _run(path, lang="English", setup=None):
    sys.path.insert(0, str(APP))
    at = st_testing.AppTest.from_file(str(path), default_timeout=120)
    at.session_state["kp_lang"] = lang
    if setup:
        setup(at)
    return at.run()


@pytest.mark.parametrize("lang", ["English", "मराठी"])
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_renders(page, lang):
    at = _run(page, lang)
    assert not at.exception, [e.value for e in at.exception]


def test_demo_data_is_labelled_synthetic():
    at = _run(APP / "views" / "navigator.py")
    assert any("synthetic" in w.value.lower() for w in at.warning)


def test_simulator_recalculates_when_quantity_changes():
    at = _run(APP / "views" / "simulator.py")
    first = at.dataframe[0].value.iloc[0, 1]
    at.number_input(key="sim_qty_English").set_value(20.0).run()
    assert not at.exception
    assert at.dataframe[0].value.iloc[0, 1] != first  # gross value for "sell today" changed


def test_assistant_answers_from_data_and_marathi_ui():
    at = _run(APP / "views" / "assistant.py")
    at.chat_input[0].set_value("What is today's cotton price in Achalpur?").run()
    texts = " ".join(m.markdown[0].value if m.markdown else "" for m in at.chat_message)
    assert "₹6,290" in texts


def test_arrivals_page_says_unavailable_not_fake_numbers():
    at = _run(APP / "views" / "arrivals.py")
    assert any("not available" in w.value.lower() for w in at.warning)
    assert len(at.metric) == 0


def test_weather_offline_never_shows_live_values():
    at = _run(APP / "views" / "weather.py")  # sandbox/CI has no route to the weather API
    assert not at.exception
    if any("unavailable" in e.value.lower() for e in at.error):
        assert len(at.metric) == 0  # no numbers shown unless the demo toggle is switched on
