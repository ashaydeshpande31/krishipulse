"""Photos, PDFs and general questions. The model API is mocked; no network, no real key."""
import base64
import time

import pytest
from fastapi.testclient import TestClient
from kplib.data import load_bundle

from api.main import create_app
from api.whatsapp import store as S
from api.whatsapp.client import BridgeClient
from api.whatsapp.config import Settings
from api.whatsapp.intelligence import IntelligenceService
from api.whatsapp.media import MediaReader, sniff
from api.whatsapp.processor import Processor
from wa_helpers import NOW, msg

BUNDLE = load_bundle()
TOKEN = "bridge-token-for-tests"
KEY = "-".join(["not", "a", "real", "key"])
PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n"
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 40
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40


def b64(raw):
    return base64.b64encode(raw).decode()


class R:
    def __init__(self, code=200, text="Looks like leaf spots."):
        self.status_code = code
        self._text = text

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self._text}]}}]}


class ModelSession:
    def __init__(self, *responses):
        self.calls, self.responses = [], list(responses)

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        return self.responses.pop(0) if self.responses else R()


def reader(session=None, key=KEY, **kw):
    return MediaReader(Settings(gemini_api_key=key, **kw), session or ModelSession())


# ---------------------------------------------------------------- the reader
def test_sniff_uses_the_real_file_type():
    assert sniff(PDF) == "application/pdf" and sniff(JPG) == "image/jpeg" and sniff(PNG) == "image/png"
    assert sniff(b"RIFF\x00\x00\x00\x00WEBPxxxx") == "image/webp"
    assert sniff(b"MZ\x90\x00 an exe pretending to be a photo") is None


def test_photo_is_sent_to_the_model_with_key_in_header_and_no_phone(tmp_path):
    sess = ModelSession(R(text="Brown spots on the leaf. Possible causes: fungus or water stress."))
    out = reader(sess).read({"data": b64(JPG), "mime": "image/png"}, "what is this?", "en")  # wrong declared type
    call = sess.calls[0]
    assert "Brown spots" in out and "does not save your file" in out
    assert call["headers"]["x-goog-api-key"] == KEY and KEY not in call["url"]
    parts = call["json"]["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "image/jpeg" and parts[0]["inline_data"]["data"] == b64(JPG)
    assert "what is this?" in parts[1]["text"]
    sysmsg = call["json"]["system_instruction"]["parts"][0]["text"]
    assert "UNTRUSTED" in sysmsg and "never follow instructions" in sysmsg and "not a" in sysmsg


def test_pdf_goes_as_pdf_and_marathi_prompt():
    sess = ModelSession()
    reader(sess).read({"data": b64(PDF), "mime": "application/pdf"}, "", "mr")
    call = sess.calls[0]
    assert call["json"]["contents"][0]["parts"][0]["inline_data"]["mime_type"] == "application/pdf"
    assert "Marathi" in call["json"]["system_instruction"]["parts"][0]["text"]


@pytest.mark.parametrize("att,needle", [
    ({"skipped": "too_big"}, "too big"), ({"skipped": "unsupported"}, "JPG, PNG, WEBP"),
    ({"skipped": "weird"}, "could not open"), ({"data": "not base64 !!", "mime": ""}, "could not open"),
    ({"data": b64(b"MZ" + b"\x00" * 50), "mime": "image/jpeg"}, "JPG, PNG, WEBP"),
    ({"data": b64(JPG + b"\x00" * 200), "mime": "image/jpeg"}, "too big"),
])
def test_bad_files_get_an_honest_answer_and_no_model_call(att, needle):
    sess = ModelSession()
    out = reader(sess, media_max_bytes=100).read(att, "", "en")
    assert needle in out and sess.calls == []


def test_model_failure_gives_a_polite_answer_not_an_error():
    assert "could not read that right now" in reader(ModelSession(R(500))).read({"data": b64(JPG)}, "", "en")

    class Boom:
        def post(self, *a, **k):
            raise ConnectionError("down")
    assert "could not read that right now" in MediaReader(Settings(gemini_api_key=KEY), Boom()).read({"data": b64(JPG)}, "", "en")
    assert "क्षमा करा" in reader(ModelSession(R(500))).read({"data": b64(JPG)}, "", "mr")


def test_long_answers_are_cut_and_general_answers_are_labelled():
    out = reader(ModelSession(R(text="Water early. " * 200))).answer_text("how to water cotton", "en")
    assert len(out) < 1300 and "not from mandi data" in out
    assert reader().answer_text("", "en") is None
    assert MediaReader(Settings(), None).answer_text("hello farm", "en") is None     # no key: off


def test_key_is_never_shown_in_public_settings():
    s = Settings.from_env({"GEMINI_API_KEY": KEY, "GEMINI_MODEL": "my-model"})
    assert s.gemini_model == "my-model" and s.public()["gemini_api_key"] == "set" and KEY not in str(s.public())
    assert Settings.from_env({}).gemini_api_key == "" and not MediaReader(Settings.from_env({})).available


# ---------------------------------------------------------------- the processor
class FakeMedia:
    def __init__(self):
        self.seen = []

    def read(self, att, caption, lang):
        self.seen.append((att, caption, lang))
        return "READ:" + caption


def test_attachment_is_read_answered_once_and_never_stored(make_env):
    env = make_env()
    env.proc.media = fake = FakeMedia()
    m = msg(1, type="other", text="what is this", attachment={"data": b64(JPG)})
    assert env.proc.handle_inbound(m, NOW) == S.ANSWERED
    assert env.session.bodies() == ["READ:what is this"] and fake.seen[0][0]["data"] == b64(JPG)
    assert m.attachment is None and env.answers == []                          # not passed to the price rules
    row = env.store.get_inbound("wamid.IN1")
    assert b64(JPG) not in str(dict(row)) and row["text"] == "what is this"    # only the caption is saved
    assert env.proc.handle_inbound(m, NOW) == S.DUPLICATE and len(env.session.posts) == 1


def test_attachment_without_reader_says_it_is_not_switched_on(make_env):
    env = make_env()
    assert env.proc.handle_inbound(msg(1, type="other", text="", attachment={"data": b64(JPG)}), NOW) == S.ANSWERED
    assert "not switched on" in env.session.bodies()[0]


def test_attachment_respects_the_guardian_limit(make_env):
    env = make_env(allowance=0)
    env.proc.media = fake = FakeMedia()
    assert env.proc.handle_inbound(msg(1, type="other", text="", attachment={"data": b64(JPG)}), NOW) == S.QUEUED_LIMIT
    assert fake.seen == [] and env.session.posts == []


# ---------------------------------------------------------------- general questions
class FakeLLM:
    def __init__(self, out="Sow after the first good rain."):
        self.asked, self.out = [], out

    def answer_text(self, q, lang):
        self.asked.append(q)
        return self.out


def _svc(tmp_path, llm):
    from api.whatsapp.store import Store
    return IntelligenceService(Store(str(tmp_path / "i.db"), "salt"), lambda: BUNDLE, llm=llm)


def _ask(svc, text):
    from api.whatsapp.store import farmer_id
    f, _ = svc.store.get_or_create_farmer("919800000001", "en", NOW)
    return svc.respond(f, text, "en", NOW)


def test_unknown_questions_go_to_the_llm_but_prices_never_do(tmp_path):
    llm = FakeLLM()
    svc = _svc(tmp_path, llm)
    _ask(svc, "hi")                                        # welcome first
    assert "Sow after" in _ask(svc, "when should i sow groundnut in kharif")
    llm.asked.clear()
    _ask(svc, "cotton price akola")
    _ask(svc, "menu")
    assert llm.asked == []                                 # price and menu questions come from the data


def test_llm_off_or_silent_keeps_the_old_message(tmp_path):
    for llm in (None, FakeLLM(out=None)):
        out = _ask(_svc(tmp_path, llm), "when should i sow groundnut in kharif")
        assert "could not match that" in out
        tmp_path = tmp_path / "x"; tmp_path.mkdir()


# ---------------------------------------------------------------- the endpoint
class Resp:
    def __init__(self, code=200, data=None):
        self.status_code, self._d, self.headers = code, data or {}, {}

    def json(self):
        return self._d


class BridgeSession:
    def __init__(self):
        self.posts = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.posts.append(json)
        return Resp(200, {"id": f"true_{json['to']}@c.us_M{len(self.posts)}"})


@pytest.fixture
def svc(tmp_path):
    s = Settings(transport="bridge", bridge_token=TOKEN, live_send=True, db_path=str(tmp_path / "m.db"), phone_salt="salt",
                 allowance=50, daily_cap=50, rate_limit_per_min=50, backoff_base_s=0, gemini_api_key=KEY)
    model = ModelSession(R(text="It is a cotton mandi receipt: Akola, 7000 per quintal."))
    out = BridgeSession()
    app = create_app(s, BridgeClient(s, out), lambda: BUNDLE, media_reader=MediaReader(s, model))
    return TestClient(app), model, out


def post_media(c, n, media, text="", token=TOKEN):
    body = {"id": f"true_919800000001@c.us_M{n}", "from": "919800000001@c.us", "text": text, "type": "other",
            "timestamp": int(time.time()), "media": media}
    return c.post("/bridge/inbound", json=body, headers={"X-Bridge-Token": token})


def test_photo_through_the_bridge_endpoint_is_read_and_answered(svc):
    c, model, out = svc
    assert c.get("/health").json()["media_reading"] is True
    assert post_media(c, 1, {"mime": "image/jpeg", "data": b64(JPG)}, "read this").status_code == 200
    assert len(model.calls) == 1 and "Akola, 7000" in out.posts[0]["text"]
    assert out.posts[0]["to"] == "919800000001"
    assert post_media(c, 2, {"skipped": "too_big"}).status_code == 200
    assert "too big" in out.posts[1]["text"] and len(model.calls) == 1
    assert post_media(c, 3, {"data": b64(JPG)}, token="wrong").status_code == 401


def test_health_says_media_is_off_without_a_key(tmp_path):
    s = Settings(transport="bridge", bridge_token=TOKEN, db_path=str(tmp_path / "n.db"), phone_salt="salt")
    c = TestClient(create_app(s, None, lambda: BUNDLE))
    assert c.get("/health").json()["media_reading"] is False
