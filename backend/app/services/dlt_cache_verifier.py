"""Bounded TTL cache for DLT SMS sender-ID verification with lookalike spoof detection."""

from __future__ import annotations

from collections import OrderedDict
import threading
import time
from typing import Any

KNOWN_DLT_SENDERS: dict[str, str] = {
    "SBIINB": "State Bank of India",
    "HDFCBK": "HDFC Bank",
    "ICICIB": "ICICI Bank",
    "AXISBK": "Axis Bank",
    "UIDAIX": "UIDAI",
    "ITDEPT": "Income Tax Dept",
    "NPCIUP": "NPCI / UPI",
}

_HOMOGLYPH_MAP = str.maketrans({"0": "O", "1": "I", "5": "S", "8": "B"})


def _edit_distance_le1(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(1 for x, y in zip(a, b) if x != y) == 1
    short, long_s = (a, b) if len(a) < len(b) else (b, a)
    i = j = diffs = 0
    while i < len(short) and j < len(long_s):
        if short[i] == long_s[j]:
            i += 1
            j += 1
        else:
            diffs += 1
            if diffs > 1:
                return False
            j += 1
    return True


class DltSenderCache:
    """Thread-safe bounded LRU+TTL cache for DLT sender-ID lookups with spoof detection."""

    def __init__(self, *, ttl_seconds: float = 300.0, max_entries: int = 512) -> None:
        self.ttl_seconds = max(1.0, float(ttl_seconds))
        self.max_entries = max(1, int(max_entries))
        self._lock = threading.RLock()
        self._cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._hits = 0
        self._misses = 0

    def reset(self) -> None:
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def invalidate(self, sender_id: str) -> None:
        with self._lock:
            self._cache.pop(self._normalize_header(sender_id), None)

    @staticmethod
    def _normalize_header(raw: str) -> str:
        text = (raw or "").strip().upper()
        if "-" in text:
            text = text.rsplit("-", 1)[1]
        return text

    def verify(self, sender_id: str, *, now_ts: float | None = None) -> dict[str, Any]:
        norm = self._normalize_header(sender_id)
        if not norm:
            raise ValueError("sender_id is required")
        ts = time.time() if now_ts is None else float(now_ts)

        with self._lock:
            entry = self._cache.get(norm)
            if entry is not None:
                expires_at, cached_result = entry
                if ts < expires_at:
                    self._hits += 1
                    self._cache.move_to_end(norm)
                    return {**cached_result, "cache_hit": True, "stale": False}
                del self._cache[norm]

            self._misses += 1

        if norm in KNOWN_DLT_SENDERS:
            result = {
                "sender_id": norm,
                "status": "verified",
                "entity_name": KNOWN_DLT_SENDERS[norm],
                "spoof_of": None,
                "risk_band": "low",
            }
        else:
            folded = norm.translate(_HOMOGLYPH_MAP)
            spoof_target = next(
                (k for k in sorted(KNOWN_DLT_SENDERS.keys()) if _edit_distance_le1(folded, k)),
                None,
            )
            if spoof_target:
                result = {
                    "sender_id": norm,
                    "status": "suspected_spoof",
                    "entity_name": None,
                    "spoof_of": spoof_target,
                    "risk_band": "high",
                }
            else:
                result = {
                    "sender_id": norm,
                    "status": "unknown",
                    "entity_name": None,
                    "spoof_of": None,
                    "risk_band": "medium",
                }

        with self._lock:
            self._cache[norm] = (ts + self.ttl_seconds, result)
            self._cache.move_to_end(norm)
            while len(self._cache) > self.max_entries:
                self._cache.popitem(last=False)

        return {**result, "cache_hit": False, "stale": False}

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "hits": self._hits,
                "misses": self._misses,
                "entries": len(self._cache),
                "max_entries": self.max_entries,
                "ttl_seconds": self.ttl_seconds,
            }


dlt_sender_cache = DltSenderCache()
