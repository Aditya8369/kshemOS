"""
Resilient wrapper around the Anthropic API for the Citizen Assistant and Officer
Copilot agents. If ANTHROPIC_API_KEY is not set or an upstream failure occurs,
falls back cleanly so demo and safety flows keep responding.
"""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import os
import random
import threading
import time
from typing import Any

DEFAULT_MODEL = "claude-sonnet-5"
DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_BACKOFF_BASE_SECONDS = 0.25
DEFAULT_BACKOFF_MAX_SECONDS = 4.0
DEFAULT_CACHE_SIZE = 128
DEFAULT_CACHE_TTL_SECONDS = 300.0

_client_lock = threading.RLock()
_client = None

_cache_lock = threading.Lock()
_response_cache: OrderedDict[str, tuple[float, str]] = OrderedDict()

_metrics_lock = threading.Lock()
_metrics: dict[str, int] = {
    "success": 0,
    "fallback": 0,
    "retry": 0,
    "cache_hit": 0,
    "cache_miss": 0,
}


def _env_float(name: str, default: float, *, minimum: float = 0.0) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(minimum, value)


def _env_int(name: str, default: int, *, minimum: int = 0) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, value)


def _get_model() -> str:
    return (os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL


def _get_timeout() -> float:
    return _env_float("ANTHROPIC_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS, minimum=0.5)


def _get_max_retries() -> int:
    return _env_int("ANTHROPIC_MAX_RETRIES", DEFAULT_MAX_RETRIES, minimum=0)


def _get_cache_ttl() -> float:
    return _env_float("ANTHROPIC_CACHE_TTL_SECONDS", DEFAULT_CACHE_TTL_SECONDS, minimum=0.0)


def _get_cache_size() -> int:
    return _env_int("ANTHROPIC_CACHE_MAX_SIZE", DEFAULT_CACHE_SIZE, minimum=0)


def _record_metric(name: str) -> None:
    with _metrics_lock:
        _metrics[name] = _metrics.get(name, 0) + 1


def get_gateway_metrics() -> dict[str, int]:
    """Return a copy of gateway call counters without prompt content or secrets."""
    with _metrics_lock:
        return dict(_metrics)


def reset_client_state(*, clear_cache: bool = True, reset_metrics: bool = False) -> None:
    """Reset the cached Anthropic client (and optionally cache/metrics) safely."""
    global _client
    with _client_lock:
        _client = None
    if clear_cache:
        with _cache_lock:
            _response_cache.clear()
    if reset_metrics:
        with _metrics_lock:
            for key in _metrics:
                _metrics[key] = 0


def _get_client():
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                api_key = os.environ.get("ANTHROPIC_API_KEY")
                if not api_key:
                    return None
                import anthropic
                _client = anthropic.Anthropic(
                    api_key=api_key,
                    timeout=_get_timeout(),
                    max_retries=0,
                )
    return _client


def _cache_key(model: str, system_prompt: str, user_prompt: str, max_tokens: int) -> str:
    digest = hashlib.sha256()
    digest.update(model.encode("utf-8"))
    digest.update(b"\x00")
    digest.update(str(max_tokens).encode("utf-8"))
    digest.update(b"\x00")
    digest.update((system_prompt or "").encode("utf-8"))
    digest.update(b"\x00")
    digest.update((user_prompt or "").encode("utf-8"))
    return digest.hexdigest()


def _cache_get(key: str, ttl_seconds: float) -> str | None:
    if ttl_seconds <= 0:
        return None
    now = time.monotonic()
    with _cache_lock:
        item = _response_cache.get(key)
        if item is None:
            return None
        expires_at, text = item
        if expires_at <= now:
            del _response_cache[key]
            return None
        _response_cache.move_to_end(key)
        return text


def _cache_set(key: str, text: str, max_size: int, ttl_seconds: float) -> None:
    if max_size <= 0 or ttl_seconds <= 0:
        return
    expires_at = time.monotonic() + ttl_seconds
    with _cache_lock:
        _response_cache[key] = (expires_at, text)
        _response_cache.move_to_end(key)
        while len(_response_cache) > max_size:
            _response_cache.popitem(last=False)


def _is_retryable_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        if status_code in (408, 429) or status_code >= 500:
            return True
        if 400 <= status_code < 500:
            return False

    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return True

    exc_name = type(exc).__name__.lower()
    if any(token in exc_name for token in ("auth", "permission", "badrequest", "validation", "notfound")):
        return False
    return any(token in exc_name for token in ("ratelimit", "timeout", "connection", "internalserver", "overloaded"))


def _fallback_text(user_prompt: str, reason: str) -> str:
    if reason == "missing_api_key":
        return (
            "[Claude API key not configured — set ANTHROPIC_API_KEY to enable live "
            "multilingual responses, FIR drafting, and case summaries. Showing a "
            "placeholder response for demo purposes.]\n\n"
            f"Placeholder answer for: {user_prompt[:200]}"
        )
    return (
        "[Claude service temporarily unavailable — showing a safe fallback response. "
        "Please retry shortly or contact official helpline 1930 for urgent assistance.]\n\n"
        f"Summary request preview: {user_prompt[:200]}"
    )


def _extract_response_text(response: Any) -> str:
    content = getattr(response, "content", None) or []
    parts = [block.text for block in content if getattr(block, "type", None) == "text"]
    return "\n".join(parts).strip()


def _extract_tokens_used(response: Any) -> int | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    input_tokens = getattr(usage, "input_tokens", None)
    output_tokens = getattr(usage, "output_tokens", None)
    if isinstance(input_tokens, int) and isinstance(output_tokens, int):
        return input_tokens + output_tokens
    return None


def ask_claude_with_metadata(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 500,
    *,
    use_cache: bool = False,
) -> dict[str, Any]:
    """Call Anthropic Claude with timeouts, bounded retry backoff, and structured metadata."""
    start = time.monotonic()
    model = _get_model()
    timeout = _get_timeout()
    max_retries = _get_max_retries()
    cache_ttl = _get_cache_ttl()
    cache_size = _get_cache_size()

    if use_cache:
        key = _cache_key(model, system_prompt, user_prompt, max_tokens)
        cached = _cache_get(key, cache_ttl)
        if cached is not None:
            _record_metric("cache_hit")
            return {
                "text": cached,
                "model": model,
                "fallback_used": False,
                "reason": "cache_hit",
                "attempts": 0,
                "cache_hit": True,
                "latency_ms": round((time.monotonic() - start) * 1000, 2),
                "tokens_used": None,
            }
        _record_metric("cache_miss")
    else:
        key = None

    client = _get_client()
    if client is None:
        _record_metric("fallback")
        return {
            "text": _fallback_text(user_prompt, "missing_api_key"),
            "model": model,
            "fallback_used": True,
            "reason": "missing_api_key",
            "attempts": 0,
            "cache_hit": False,
            "latency_ms": round((time.monotonic() - start) * 1000, 2),
            "tokens_used": None,
        }

    last_reason = "upstream_error"
    attempts = 0
    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        try:
            response = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                timeout=timeout,
            )
            text = _extract_response_text(response)
            if use_cache and key is not None and text:
                _cache_set(key, text, cache_size, cache_ttl)
            _record_metric("success")
            return {
                "text": text,
                "model": model,
                "fallback_used": False,
                "reason": None,
                "attempts": attempts,
                "cache_hit": False,
                "latency_ms": round((time.monotonic() - start) * 1000, 2),
                "tokens_used": _extract_tokens_used(response),
            }
        except Exception as exc:
            retryable = _is_retryable_error(exc)
            last_reason = "retryable_error" if retryable else "non_retryable_error"
            if not retryable or attempt >= max_retries:
                break
            _record_metric("retry")
            exp_delay = min(DEFAULT_BACKOFF_MAX_SECONDS, DEFAULT_BACKOFF_BASE_SECONDS * (2 ** attempt))
            jitter = random.uniform(0.0, exp_delay * 0.25)
            time.sleep(exp_delay + jitter)

    _record_metric("fallback")
    return {
        "text": _fallback_text(user_prompt, last_reason),
        "model": model,
        "fallback_used": True,
        "reason": last_reason,
        "attempts": attempts,
        "cache_hit": False,
        "latency_ms": round((time.monotonic() - start) * 1000, 2),
        "tokens_used": None,
    }


def ask_claude(system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
    """Backward-compatible wrapper returning response text or safe fallback text."""
    return ask_claude_with_metadata(system_prompt, user_prompt, max_tokens=max_tokens)["text"]
