import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_secrets  # noqa: E402
import run_alerts  # noqa: E402
from kplib.data import Bundle  # noqa: E402


def test_repo_has_no_committed_secrets():
    assert check_secrets.scan(ROOT) == []


def test_secret_scanner_detects_known_patterns(tmp_path):
    (tmp_path / "bad.py").write_text('token = "dapi' + "a" * 32 + '"\npassword = "hunter2hunter2"\n')
    kinds = {k for _, _, k in check_secrets.scan(tmp_path)}
    assert "Databricks token" in kinds and "Hard-coded secret" in kinds
    (tmp_path / "good.py").write_text("x = 1\n")
    assert all(f != "good.py" for f, _, _ in check_secrets.scan(tmp_path))


def test_no_credentials_in_frontend_code():
    for p in (ROOT / "app").rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        assert "dapi" not in text and "personal_access_token" not in text.lower(), p


def _bundle():
    idx = pd.date_range("2026-12-01", periods=12)
    prices = pd.DataFrame({"commodity": "Cotton", "market": "Akola", "date": idx, "modal_price": [6000.0] * 11 + [6600.0]})
    return Bundle(prices, pd.DataFrame(), pd.DataFrame(), None, "demo", "Demo", "now", True)


def test_run_alerts_job_dedupes_and_retries(tmp_path, monkeypatch):
    rules = tmp_path / "r.json"
    rules.write_text(json.dumps([{"kind": "above", "crop": "Cotton", "market": "Akola", "threshold": 6500}]))
    state = tmp_path / "s.json"
    argv = ["--rules", str(rules), "--state", str(state)]
    monkeypatch.setenv("KP_ALERT_WEBHOOK_URL", "http://example.invalid/hook")

    monkeypatch.setattr(run_alerts, "make_poster", lambda url: (lambda a: (_ for _ in ()).throw(ConnectionError("down"))))
    assert run_alerts.main(argv, bundle=_bundle()) == 1
    from kplib.alerts import AlertState
    assert AlertState(state).sent == set()  # failure: nothing marked as sent

    sent = []
    monkeypatch.setattr(run_alerts, "make_poster", lambda url: sent.append)
    assert run_alerts.main(argv, bundle=_bundle()) == 0 and len(sent) == 1
    assert run_alerts.main(argv, bundle=_bundle()) == 0 and len(sent) == 1  # second run: no duplicate
