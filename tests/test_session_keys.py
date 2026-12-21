"""API keys pasted in the UI: memory only, expiring, never echoed or written to disk."""
import time

import pytest

from splitwise_analytics.web import SessionKeys

from .conftest import FakeAsk

KEY = "test-secret-key-0123456789"


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_set_get_forget():
    keys = SessionKeys(minutes=30)
    assert keys.get("gemini") is None and keys.minutes_left("gemini") is None
    keys.set("gemini", KEY)
    keys.set("claude", "other-key-0123456789")
    assert keys.get("gemini") == KEY and keys.minutes_left("gemini") == 30
    keys.forget("gemini")
    assert keys.get("gemini") is None and keys.get("claude")
    keys.forget()
    assert keys.get("claude") is None


def test_expires_after_idle_time_and_use_extends_it():
    clock = Clock()
    keys = SessionKeys(minutes=30, clock=clock)
    keys.set("gemini", KEY)
    clock.t = 29 * 60
    assert keys.get("gemini") == KEY          # use resets the idle timer
    clock.t = 29 * 60 + 25 * 60
    assert keys.minutes_left("gemini") == 5   # checking does not extend it
    clock.t = 29 * 60 + 31 * 60
    assert keys.get("gemini") is None


def wait_done(client):
    for _ in range(100):
        s = client.get("/api/ai/status").get_json()
        if not s["running"]:
            return s
        time.sleep(0.05)
    raise AssertionError("AI job did not finish")


def test_key_endpoint_validation(client):
    assert client.post("/api/ai/key", json={"provider": "nope", "key": KEY}).status_code == 400
    assert client.post("/api/ai/key", json={"provider": "gemini", "key": "short"}).status_code == 400
    assert client.post("/api/ai/key", json={"provider": "gemini", "key": "has space 0123456789"}).status_code == 400


def test_key_used_for_run_never_echoed_or_saved(app, client, state, tmp_path):
    seen = []
    state.ai_client_factory = lambda api_key=None: seen.append(api_key) or object()
    r = client.post("/api/ai/key", json={"provider": "gemini", "key": f"  {KEY}  "})
    assert r.status_code == 200 and KEY not in r.get_data(as_text=True)
    prov = {p["id"]: p for p in client.get("/api/ai/preview").get_json()["providers"]}
    assert prov["gemini"]["session_key"] is True and prov["claude"]["session_key"] is False
    assert KEY not in client.get("/api/ai/preview").get_data(as_text=True)

    client.post("/api/ai/start", json={"provider": "gemini"})
    wait_done(client)
    assert seen == [KEY]                                   # the client got the session key
    client.get("/api/download")
    for f in tmp_path.rglob("*"):                          # nothing on disk contains it
        if f.is_file():
            assert KEY.encode() not in f.read_bytes(), f
    assert state.session_keys.get("gemini") == KEY         # kept until forgotten / expired

    assert client.post("/api/ai/forget", json={"provider": "gemini"}).status_code == 200
    assert state.session_keys.get("gemini") is None


def test_forget_key_after_run(client, state):
    client.post("/api/ai/key", json={"provider": "claude", "key": KEY})
    client.post("/api/ai/start", json={"provider": "claude", "forget_key_after": True})
    wait_done(client)
    assert state.session_keys.get("claude") is None


def test_error_messages_never_contain_the_key(client, state):
    class Leaky(FakeAsk):
        def __call__(self, client_, descriptions, paths):
            raise RuntimeError(f"bad key {KEY} rejected")
    state.ai_ask = Leaky()
    client.post("/api/ai/key", json={"provider": "gemini", "key": KEY})
    client.post("/api/ai/start", json={"provider": "gemini"})
    s = wait_done(client)
    assert KEY not in s["error"] and "***" in s["error"]


def test_forget_all(client, state):
    client.post("/api/ai/key", json={"provider": "claude", "key": KEY})
    client.post("/api/ai/key", json={"provider": "gemini", "key": KEY})
    client.post("/api/ai/forget", json={})
    assert state.session_keys.get("claude") is None and state.session_keys.get("gemini") is None
