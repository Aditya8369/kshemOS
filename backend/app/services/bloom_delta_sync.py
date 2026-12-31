"""Versioned privacy-preserving Bloom filter with incremental delta sync and false-positive telemetry."""

from __future__ import annotations

import base64
import hashlib
import threading
from typing import Any


class DeltaBloomFilter:
    """Thread-safe Bloom filter supporting epoch-based incremental bit deltas and saturation telemetry."""

    def __init__(
        self,
        bit_size: int = 2048,
        hash_count: int = 4,
        max_epoch_history: int = 32,
        max_saturation: float = 0.5,
    ) -> None:
        if bit_size < 64 or bit_size % 8 != 0:
            raise ValueError("bit_size must be a multiple of 8 and >= 64")
        if hash_count < 1 or hash_count > 16:
            raise ValueError("hash_count must be between 1 and 16")
        if not (0.0 < max_saturation < 1.0):
            raise ValueError("max_saturation must be between 0.0 and 1.0")

        self.bit_size = bit_size
        self.hash_count = hash_count
        self.max_epoch_history = max(1, max_epoch_history)
        self.max_saturation = max_saturation
        self._lock = threading.RLock()
        self._bits = bytearray(bit_size // 8)
        self._set_bits = 0
        self._item_count = 0
        self._epoch = 0
        self._epoch_deltas: dict[int, list[int]] = {}
        self._min_retained_epoch = 0

    def _positions(self, item: str) -> list[int]:
        raw = item.strip().lower().encode("utf-8")
        digest = hashlib.sha256(raw).digest()
        h1 = int.from_bytes(digest[:8], "big")
        h2 = int.from_bytes(digest[8:16], "big") or 1
        return [(h1 + i * h2) % self.bit_size for i in range(self.hash_count)]

    def add(self, item: str) -> int:
        """Insert an indicator, advancing the epoch and recording flipped bit positions."""
        if not item or not str(item).strip():
            raise ValueError("Indicator must be a non-empty string")
        with self._lock:
            flipped: list[int] = []
            for pos in self._positions(str(item)):
                byte_idx = pos // 8
                mask = 1 << (pos % 8)
                if not (self._bits[byte_idx] & mask):
                    self._bits[byte_idx] |= mask
                    self._set_bits += 1
                    flipped.append(pos)
            self._item_count += 1
            self._epoch += 1
            self._epoch_deltas[self._epoch] = flipped
            while len(self._epoch_deltas) > self.max_epoch_history:
                oldest = self._min_retained_epoch + 1
                self._epoch_deltas.pop(oldest, None)
                self._min_retained_epoch = oldest
            return self._epoch

    def might_contain(self, item: str) -> bool:
        """Probabilistic membership test (false positives possible; false negatives impossible)."""
        if not item or not str(item).strip():
            return False
        with self._lock:
            return all(
                bool(self._bits[pos // 8] & (1 << (pos % 8)))
                for pos in self._positions(str(item))
            )

    def get_telemetry(self) -> dict[str, Any]:
        with self._lock:
            saturation = self._set_bits / self.bit_size
            est_fpr = saturation ** self.hash_count
            return {
                "epoch": self._epoch,
                "bit_size": self.bit_size,
                "hash_count": self.hash_count,
                "set_bit_count": self._set_bits,
                "item_count": self._item_count,
                "saturation_ratio": round(saturation, 6),
                "estimated_false_positive_rate": round(est_fpr, 6),
                "rotation_recommended": saturation >= self.max_saturation,
                "max_saturation": self.max_saturation,
                "note": "Probabilistic Bloom filter; false positives are possible.",
            }

    def export_delta(self, since_epoch: int) -> dict[str, Any]:
        """Return compact flipped-bit delta since since_epoch, or full snapshot if out of window."""
        if since_epoch < 0:
            raise ValueError("since_epoch must be >= 0")
        with self._lock:
            if since_epoch == self._epoch:
                return {
                    "mode": "up_to_date",
                    "from_epoch": since_epoch,
                    "to_epoch": self._epoch,
                    "bit_indices": [],
                    "telemetry": self.get_telemetry(),
                }
            if since_epoch < self._min_retained_epoch or since_epoch > self._epoch:
                return {
                    "mode": "full_sync",
                    "from_epoch": since_epoch,
                    "to_epoch": self._epoch,
                    "bitset_b64": base64.b64encode(bytes(self._bits)).decode("ascii"),
                    "telemetry": self.get_telemetry(),
                }
            merged_bits: set[int] = set()
            for ep in range(since_epoch + 1, self._epoch + 1):
                merged_bits.update(self._epoch_deltas.get(ep, ()))
            return {
                "mode": "delta",
                "from_epoch": since_epoch,
                "to_epoch": self._epoch,
                "bit_indices": sorted(merged_bits),
                "telemetry": self.get_telemetry(),
            }

    def apply_delta(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Idempotently apply a delta or full_sync payload to a replica filter."""
        mode = payload.get("mode")
        with self._lock:
            if mode == "full_sync":
                raw = base64.b64decode(payload["bitset_b64"], validate=True)
                if len(raw) != len(self._bits):
                    raise ValueError("Mismatched Bloom filter bit_size in full_sync payload")
                self._bits = bytearray(raw)
                self._set_bits = sum(b.bit_count() for b in self._bits)
                self._epoch = int(payload["to_epoch"])
                return {"applied_mode": "full_sync", "epoch": self._epoch}
            if mode == "delta":
                for pos in payload.get("bit_indices", []):
                    p = int(pos)
                    if not (0 <= p < self.bit_size):
                        raise ValueError(f"Bit index {p} out of range")
                    byte_idx = p // 8
                    mask = 1 << (p % 8)
                    if not (self._bits[byte_idx] & mask):
                        self._bits[byte_idx] |= mask
                        self._set_bits += 1
                self._epoch = max(self._epoch, int(payload["to_epoch"]))
                return {"applied_mode": "delta", "epoch": self._epoch}
            if mode == "up_to_date":
                return {"applied_mode": "up_to_date", "epoch": self._epoch}
            raise ValueError(f"Unsupported sync mode: {mode}")

    def rotate_if_saturated(self) -> bool:
        """Reset filter to a fresh epoch when saturation exceeds max_saturation."""
        with self._lock:
            if (self._set_bits / self.bit_size) < self.max_saturation:
                return False
            self._bits = bytearray(self.bit_size // 8)
            self._set_bits = 0
            self._item_count = 0
            self._epoch += 1
            self._epoch_deltas.clear()
            self._min_retained_epoch = self._epoch
            return True


delta_regional_bloom = DeltaBloomFilter()
