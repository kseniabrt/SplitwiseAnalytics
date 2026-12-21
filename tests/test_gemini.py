import json
from types import SimpleNamespace

import pytest
from google.genai import errors

from splitwise_analytics import categorizer, config
from splitwise_analytics.categorizer import AIError, Taxonomy

PATHS = Taxonomy(None).paths()


class FakeModels:
    """Stands in for client.models: raises the queued errors, then answers."""

    def __init__(self, text, fail_with=()):
        self.text, self.fail_with, self.calls = text, list(fail_with), []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail_with:
            raise self.fail_with.pop(0)
        return SimpleNamespace(text=self.text)


def gemini_client(text, fail_with=()):
    models = FakeModels(text, fail_with)
    return SimpleNamespace(models=models), models


ANSWER = json.dumps({"results": [{"id": 0, "path": "Groceries", "item": "Nitzat HaDuvdevan", "confident": True}]})


def rate_limited():
    return errors.APIError(429, {"error": {"code": 429, "message": "Resource exhausted", "status": "RESOURCE_EXHAUSTED"}})


def test_gemini_request_and_parse():
    client, models = gemini_client(ANSWER)
    out = categorizer._ask_gemini(client, ["ניצת"], PATHS)
    assert out[0]["item"] == "Nitzat HaDuvdevan"
    call = models.calls[0]
    assert call["model"] == config.GEMINI_MODEL
    assert "0: ניצת" in call["contents"]
    for leak in ["ILS", "YB", "KB", "2024"]:
        assert leak not in call["contents"]
    cfg = call["config"]
    assert cfg["response_mime_type"] == "application/json"
    assert cfg["system_instruction"] == categorizer.AI_SYSTEM_PROMPT
    assert "Home/Rent" in cfg["response_json_schema"]["properties"]["results"]["items"]["properties"]["path"]["enum"]


def test_gemini_retries_rate_limit_then_succeeds():
    client, models = gemini_client(ANSWER, fail_with=[rate_limited(), rate_limited()])
    waits = []
    out = categorizer._ask_gemini(client, ["x"], PATHS, sleep=waits.append)
    assert out[0]["path"] == "Groceries"
    assert waits == [config.GEMINI_RETRY_SECONDS, config.GEMINI_RETRY_SECONDS * 2]


def test_gemini_rate_limit_exhausted():
    client, _ = gemini_client(ANSWER, fail_with=[rate_limited()] * (config.GEMINI_MAX_RETRIES + 1))
    with pytest.raises(AIError, match="rate limit"):
        categorizer._ask_gemini(client, ["x"], PATHS, sleep=lambda s: None)


def test_gemini_bad_key_and_other_errors():
    bad_key = errors.ClientError(400, {"error": {"code": 400, "message": "API key not valid.", "status": "INVALID_ARGUMENT"}})
    client, _ = gemini_client(ANSWER, fail_with=[bad_key])
    with pytest.raises(AIError, match="rejected the API key"):
        categorizer._ask_gemini(client, ["x"], PATHS)
    server = errors.ServerError(500, {"error": {"code": 500, "message": "internal", "status": "INTERNAL"}})
    client, _ = gemini_client(ANSWER, fail_with=[server])
    with pytest.raises(AIError, match="Gemini API error \\(500\\)"):
        categorizer._ask_gemini(client, ["x"], PATHS)


def test_gemini_empty_answer():
    client, _ = gemini_client("")
    with pytest.raises(AIError, match="empty"):
        categorizer._ask_gemini(client, ["x"], PATHS)


def test_gemini_credentials_and_client(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert categorizer.gemini_credentials_available() is False
    with pytest.raises(AIError, match="No Gemini API key"):
        categorizer.default_gemini_client()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    assert categorizer.gemini_credentials_available() is True
    assert categorizer.default_gemini_client() is not None   # no network call on construction


def test_providers_and_default(monkeypatch):
    for v in ("SPLITWISE_AI_PROVIDER", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE",
              "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(categorizer, "credentials_available", lambda: False)
    p = categorizer.providers()
    assert set(p) == {"claude", "gemini"}
    assert "improve" in p["gemini"].privacy_note
    assert categorizer.default_provider() == "claude"          # nothing set up
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert categorizer.default_provider() == "gemini"          # the one that has a key
    monkeypatch.setenv("SPLITWISE_AI_PROVIDER", "Claude")
    assert categorizer.default_provider() == "claude"          # explicit choice wins


def test_clients_accept_session_key(monkeypatch):
    for v in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    assert categorizer.default_gemini_client(api_key="session-key-123") is not None
    claude = categorizer.default_ai_client(api_key="session-key-123")
    assert claude.api_key == "session-key-123"
