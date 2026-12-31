"""Focused unit tests for resilient Anthropic gateway behavior in claude_client."""

from types import SimpleNamespace
from unittest.mock import patch

from app.services import claude_client


class _FakeBlock:
    def __init__(self, text: str):
        self.type = "text"
        self.text = text


class _FakeResponse:
    def __init__(self, text: str, input_tokens: int = 10, output_tokens: int = 20):
        self.content = [_FakeBlock(text)]
        self.usage = SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens)


class _RetryableError(Exception):
    status_code = 429


class _AuthError(Exception):
    status_code = 401


def test_missing_api_key_returns_structured_fallback():
    claude_client.reset_client_state(clear_cache=True, reset_metrics=True)
    with patch.dict("os.environ", {"ANTHROPIC_API_KEY": ""}, clear=False):
        res = claude_client.ask_claude_with_metadata("sys", "hello")
        assert res["fallback_used"] is True
        assert res["reason"] == "missing_api_key"
        assert "not configured" in res["text"]


def test_retry_succeeds_after_transient_error():
    claude_client.reset_client_state(clear_cache=True, reset_metrics=True)
    calls = {"count": 0}

    def fake_create(**kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise _RetryableError("rate limited")
        return _FakeResponse("recovered answer")

    fake_client = SimpleNamespace(messages=SimpleNamespace(create=fake_create))
    with (
        patch.dict("os.environ", {"ANTHROPIC_MAX_RETRIES": "2"}, clear=False),
        patch.object(claude_client, "_get_client", return_value=fake_client),
        patch("app.services.claude_client.time.sleep", return_value=None),
    ):
        res = claude_client.ask_claude_with_metadata("sys", "prompt")
        assert res["fallback_used"] is False
        assert res["text"] == "recovered answer"
        assert res["attempts"] == 2
        assert res["tokens_used"] == 30


def test_non_retryable_error_fails_fast_without_retries():
    claude_client.reset_client_state(clear_cache=True, reset_metrics=True)
    calls = {"count": 0}

    def fake_create(**kwargs):
        calls["count"] += 1
        raise _AuthError("invalid key")

    fake_client = SimpleNamespace(messages=SimpleNamespace(create=fake_create))
    with (
        patch.dict("os.environ", {"ANTHROPIC_MAX_RETRIES": "3"}, clear=False),
        patch.object(claude_client, "_get_client", return_value=fake_client),
    ):
        res = claude_client.ask_claude_with_metadata("sys", "prompt")
        assert res["fallback_used"] is True
        assert res["reason"] == "non_retryable_error"
        assert res["attempts"] == 1
        assert calls["count"] == 1


def test_opt_in_cache_returns_cached_response():
    claude_client.reset_client_state(clear_cache=True, reset_metrics=True)
    calls = {"count": 0}

    def fake_create(**kwargs):
        calls["count"] += 1
        return _FakeResponse("cached answer")

    fake_client = SimpleNamespace(messages=SimpleNamespace(create=fake_create))
    with patch.object(claude_client, "_get_client", return_value=fake_client):
        first = claude_client.ask_claude_with_metadata("sys", "q", use_cache=True)
        second = claude_client.ask_claude_with_metadata("sys", "q", use_cache=True)
        assert first["cache_hit"] is False
        assert second["cache_hit"] is True
        assert second["text"] == "cached answer"
        assert calls["count"] == 1
