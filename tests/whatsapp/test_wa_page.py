"""The Streamlit WhatsApp page: the simulation shows the free-tier guardian working, in both languages."""
import sys
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = Path(__file__).resolve().parents[2] / "app"


@pytest.fixture(autouse=True)
def no_local_message_store(monkeypatch, tmp_path):
    """Never depend on a message database that happens to exist on the developer's laptop."""
    monkeypatch.setenv("KP_WA_DB", str(tmp_path / "missing.db"))
    monkeypatch.delenv("WA_DB_PATH", raising=False)


def run(lang):
    sys.path.insert(0, str(APP))
    at = st_testing.AppTest.from_file(str(APP / "views" / "whatsapp.py"), default_timeout=180)
    at.session_state["kp_lang"] = lang
    return at.run()


def button(at, *needles):
    return [b for b in at.button if any(n in b.label for n in needles)][0]


@pytest.mark.parametrize("lang", ["English", "मराठी"])
def test_simulation_hits_limit_queues_then_recovers(lang):
    at = run(lang)
    assert not at.exception
    button(at, "simulated day", "सिम्युलेटेड").click().run()
    assert not at.exception, [e.value for e in at.exception]
    vals = [m.value for m in at.metric]
    assert "6 / 6" in vals and "100.0%" in vals and "9" in vals  # 6 answered, allowance used up, 9 questions came in
    assert any("QUEUED_DUE_TO_LIMIT" in str(w.value) for w in at.warning)
    assert any("SIMULATION" in i.value or "सिम्युलेशन" in i.value for i in at.info)  # never passed off as real traffic
    button(at, "recover", "पूर्ण").click().run()
    assert not at.exception
    assert "9 / 20" in [m.value for m in at.metric]
    assert at.success  # recovery result shown


def test_no_phone_numbers_on_the_page():
    at = run("English")
    button(at, "simulated day").click().run()
    shown = " ".join(str(e.value) for e in list(at.dataframe) + list(at.markdown) + list(at.caption))
    assert "91900000000" not in shown
