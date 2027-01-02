"""WhatsApp replies that carry a chart picture or a PDF, and the full-report text. No real WhatsApp, no model."""
import base64

from kplib.data import load_bundle

from api.whatsapp import intelligence as intel
from api.whatsapp.client import BridgeClient, DryRunClient
from api.whatsapp.config import Settings
from api.whatsapp.intelligence import IntelligenceService
from api.whatsapp.processor import ANSWERED_DRY, Processor
from api.whatsapp.reports import OutFile, Reply, chart_png, report_pdf
from api.whatsapp import store as S
from api.whatsapp.store import Store
from wa_helpers import NOW, FakeResponse, msg

BUNDLE = load_bundle()


def make(tmp_path, lang="en"):
    svc = IntelligenceService(Store(str(tmp_path / "r.db"), "salt"), lambda: BUNDLE)
    f, _ = svc.store.get_or_create_farmer("919800000001", lang, NOW)
    ask = lambda text: svc.respond(svc.store.get_farmer(f["id"]), text, lang, NOW)  # noqa: E731
    ask("hi")
    return svc, ask


# ---------------------------------------------------------------- the drawings
def test_chart_and_pdf_are_real_files():
    assert chart_png(BUNDLE, "Cotton", "Akola")[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(chart_png(BUNDLE, "Cotton")) > 5000                      # every mandi when none is named
    assert report_pdf(BUNDLE, "Cotton", "Akola", {"yhat": 6100.0, "lo": 6000.0, "hi": 6200.0})[:5] == b"%PDF-"


# ---------------------------------------------------------------- what the farmer writes
def test_chart_request_returns_a_picture_and_a_short_honest_caption(tmp_path):
    _, ask = make(tmp_path)
    out = ask("cotton price chart in akola")
    assert isinstance(out, Reply) and len(out.files) == 1
    f = out.files[0]
    assert f.mime == "image/png" and f.data[:4] == b"\x89PNG" and f.name.endswith("-chart.png")
    assert "Akola" in out and "Latest" in out and "Demo data" in out and len(out) < 900


def test_pdf_request_returns_a_pdf(tmp_path):
    _, ask = make(tmp_path)
    out = ask("cotton pdf akola")
    assert out.files[0].mime == "application/pdf" and out.files[0].data[:5] == b"%PDF-"
    assert "PDF is in English" in out


def test_marathi_words_work_and_the_caption_is_marathi(tmp_path):
    _, ask = make(tmp_path, "mr")
    out = ask("अकोला कापूस भाव चार्ट")
    assert out.files and out.files[0].mime == "image/png" and "सर्वसाधारण" in out


def test_chart_without_a_crop_asks_for_the_crop_and_sends_no_file(tmp_path):
    _, ask = make(tmp_path)
    out = ask("chart")
    assert "Which crop" in out and not getattr(out, "files", ())


def test_full_report_is_text_only_and_has_everything(tmp_path):
    _, ask = make(tmp_path)
    out = ask("full report cotton akola")
    assert not getattr(out, "files", ())
    for part in ("Akola", "Modal price", "Best price today", "All mandis", "Demo data", "not included"):
        assert part in out
    assert len(out) <= 2400


def test_if_drawing_fails_the_farmer_still_gets_the_numbers(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no matplotlib")
    monkeypatch.setattr(intel, "chart_png", boom)
    _, ask = make(tmp_path)
    out = ask("cotton chart akola")
    assert not getattr(out, "files", ()) and "Modal price" in out and "could not make the picture" in out


def test_the_first_message_welcome_does_not_drop_the_file(tmp_path):
    svc = IntelligenceService(Store(str(tmp_path / "w.db"), "salt"), lambda: BUNDLE)
    f, _ = svc.store.get_or_create_farmer("919800000002", "en", NOW)
    out = svc.respond(svc.store.get_farmer(f["id"]), "cotton chart akola", "en", NOW)
    assert "Welcome" in out and out.files


# ---------------------------------------------------------------- sending
class Recorder:
    """Stands in for the bridge client and records what was sent."""
    def __init__(self, file_ok=True):
        self.calls, self.file_ok = [], file_ok

    def send(self, payload):
        from api.whatsapp.client import SendResult
        self.calls.append(("text", payload["text"]["body"]))
        return SendResult(True, wamid="wb-1", attempts=1)

    def send_file(self, to, f, caption=""):
        from api.whatsapp.client import SendResult
        self.calls.append(("file", f.name, caption))
        return SendResult(self.file_ok, wamid="wb-2" if self.file_ok else None, attempts=1, error="" if self.file_ok else "down")

    def download_media(self, _):
        return None


def proc(tmp_path, client, reply):
    s = Settings(live_send=True, db_path=str(tmp_path / "p.db"), phone_salt="salt", allowance=50, rate_limit_per_min=50)
    return Processor(s, Store(s.db_path, s.phone_salt), client, lambda farmer, text, lang, now: reply)


F = OutFile("c.png", "image/png", b"\x89PNG")


def test_a_short_reply_goes_out_as_the_file_with_the_text_as_its_caption(tmp_path):
    c = Recorder()
    assert proc(tmp_path, c, Reply("here is the chart", [F])).handle_inbound(msg(1), NOW) == S.ANSWERED
    assert c.calls == [("file", "c.png", "here is the chart")]


def test_if_the_file_cannot_be_sent_the_text_still_goes_out(tmp_path):
    c = Recorder(file_ok=False)
    assert proc(tmp_path, c, Reply("here is the chart", [F])).handle_inbound(msg(1), NOW) == S.ANSWERED
    # the captioned file failed, so the text goes out; the file is then tried once more on its own
    assert c.calls == [("file", "c.png", "here is the chart"), ("text", "here is the chart"), ("file", "c.png", "")]


def test_a_long_text_goes_first_and_the_file_follows_without_a_caption(tmp_path):
    c = Recorder()
    long = "x" * 1200
    proc(tmp_path, c, Reply(long, [F])).handle_inbound(msg(1), NOW)
    assert c.calls == [("text", long), ("file", "c.png", "")]


def test_a_plain_text_reply_is_unchanged(tmp_path):
    c = Recorder()
    proc(tmp_path, c, "just text").handle_inbound(msg(1), NOW)
    assert c.calls == [("text", "just text")]


def test_dry_run_sends_nothing_and_files_are_never_stored(tmp_path):
    p = proc(tmp_path, DryRunClient(), Reply("cap", [F]))
    assert p.handle_inbound(msg(1), NOW) == ANSWERED_DRY
    out = p.store.list_outbound()[0]
    assert "PNG" not in str(out) and out["text"] == "cap"


def test_bridge_client_sends_the_file_as_base64_with_the_token():
    posted = []

    class S:
        def post(self, url, json=None, headers=None, timeout=None):
            posted.append((url, json, headers))
            return FakeResponse(200, {"id": "true_1@c.us_AB"})

    s = Settings(bridge_url="http://127.0.0.1:3001", bridge_token="tok", transport="bridge", live_send=True)
    res = BridgeClient(s, S()).send_file("919800000001", OutFile("r.pdf", "application/pdf", b"%PDF-1"), "cap")
    assert res.ok and res.wamid.startswith("wb-")
    url, body, headers = posted[0]
    assert url.endswith("/send") and headers["X-Bridge-Token"] == "tok"
    assert body["text"] == "cap" and body["media"]["mime"] == "application/pdf"
    assert base64.b64decode(body["media"]["data"]) == b"%PDF-1"
