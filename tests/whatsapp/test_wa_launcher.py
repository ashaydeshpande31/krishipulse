"""The one-command local launcher (scripts/run_whatsapp.py): safe random secrets, no secrets in the repo."""
import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("run_whatsapp", Path(__file__).resolve().parents[2] / "scripts" / "run_whatsapp.py")
rw = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rw)


def test_each_run_gets_its_own_random_secrets(tmp_path):
    a, b = rw.build_env({}, tmp_path), rw.build_env({}, tmp_path)
    for k in ("WA_BRIDGE_TOKEN", "KP_ADMIN_TOKEN"):
        assert len(a[k]) >= 24 and a[k] != b[k]
    assert a["WA_PHONE_SALT"] == b["WA_PHONE_SALT"] and a["WA_PHONE_SALT"] != "change-me"   # the salt is kept between runs
    assert (tmp_path / ".krishipulse" / "phone_salt").exists()


def test_it_runs_in_bridge_mode_on_this_computer_only(tmp_path):
    e = rw.build_env({}, tmp_path)
    assert e["WA_TRANSPORT"] == "bridge" and e["WA_LIVE_SEND"] == "true" and e["WA_DAILY_CAP"] == "20"
    assert e["WA_BRIDGE_URL"].startswith("http://127.0.0.1:") and e["KP_API_URL"].startswith("http://127.0.0.1:")


def test_values_you_already_set_are_kept(tmp_path):
    e = rw.build_env({"WA_BRIDGE_TOKEN": "mine-mine-mine-mine-mine", "WA_DAILY_CAP": "5"}, tmp_path)
    assert e["WA_BRIDGE_TOKEN"] == "mine-mine-mine-mine-mine" and e["WA_DAILY_CAP"] == "5"


def test_the_script_holds_no_hardcoded_secret():
    src = Path(rw.__file__).read_text(encoding="utf-8")
    assert "krishi-bridge-token" not in src and "krishi-admin" not in src


def test_a_busy_port_is_noticed():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert rw.port_busy(port)
    assert not rw.port_busy(port)
