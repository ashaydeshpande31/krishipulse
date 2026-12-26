"""Shared test helpers: a MOCKED Meta Graph API (no network, no real tokens) and message builders."""
from datetime import datetime, timedelta, timezone

from api.whatsapp.webhook import InboundMessage

NOW = datetime(2026, 12, 26, 10, 30, tzinfo=timezone.utc)
FAKE_TOKEN = "FAKE-ACCESS-TOKEN-do-not-use"
FAKE_SECRET = "fake-app-secret"


class FakeResponse:
    def __init__(self, status_code=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status_code, body or {}, headers or {}

    def json(self):
        return self._body


def ok(wamid):
    return FakeResponse(200, {"messages": [{"id": wamid}]})


def err(status, code=131000, message="boom", headers=None):
    return FakeResponse(status, {"error": {"code": code, "message": message}}, headers)


class FakeSession:
    """Stands in for requests.Session. `script` holds responses (or exceptions) returned in order;
    when it is empty every POST succeeds with a fresh wamid. Every call is recorded."""

    def __init__(self):
        self.script, self.posts, self.gets = [], [], []

    def post(self, url, json=None, headers=None, timeout=None, data=None):
        self.posts.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        if self.script:
            item = self.script.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return ok(f"wamid.OUT{len(self.posts)}")

    def get(self, url, headers=None, timeout=None):
        self.gets.append(url)
        return FakeResponse(404)

    def bodies(self):
        return [p["json"].get("text", {}).get("body") for p in self.posts]


def msg(n=1, phone="919800000001", text="cotton price", age_s=5, **kw):
    """InboundMessage as the webhook parser would produce it."""
    base = dict(wamid=f"wamid.IN{n}", phone=phone, timestamp=NOW - timedelta(seconds=age_s), type="text",
                text=text, phone_number_id="1000")
    base.update(kw)
    return InboundMessage(**base)


def meta_payload(messages=(), statuses=(), phone_number_id="1000"):
    """A Meta webhook body (as a dict) with the given raw message / status dicts."""
    return {"object": "whatsapp_business_account", "entry": [{"id": "WABA", "changes": [{
        "field": "messages", "value": {"messaging_product": "whatsapp",
                                       "metadata": {"display_phone_number": "15550000000",
                                                    "phone_number_id": phone_number_id},
                                       "messages": list(messages), "statuses": list(statuses)}}]}]}


def raw_text(wamid, phone, body, ts=1766745000):
    return {"id": wamid, "from": phone, "timestamp": str(ts), "type": "text", "text": {"body": body}}
