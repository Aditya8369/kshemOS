"""Privacy-preserving salted Bloom filter and k-anonymity prefix bucket sharing."""

from __future__ import annotations

import base64
import hashlib
import threading


class SaltedBloomFilter:
    """Bit-array Bloom filter with k salted SHA-256 hash projections and bitwise-OR union."""

    def __init__(self, bit_size: int = 2048, num_hashes: int = 4, salt: str = "kshemos-mesh-v1") -> None:
        self.bit_size = bit_size
        self.num_hashes = num_hashes
        self.salt = salt
        self._bytes = bytearray((bit_size + 7) // 8)
        self._lock = threading.Lock()

    def _positions(self, indicator: str) -> list[int]:
        norm = indicator.strip().lower()
        positions: list[int] = []
        for i in range(self.num_hashes):
            digest = hashlib.sha256(f"{self.salt}:{i}:{norm}".encode("utf-8")).digest()
            val = int.from_bytes(digest[:8], "big")
            positions.append(val % self.bit_size)
        return positions

    def add(self, indicator: str) -> None:
        positions = self._positions(indicator)
        with self._lock:
            for pos in positions:
                self._bytes[pos // 8] |= 1 << (pos % 8)

    def might_contain(self, indicator: str) -> bool:
        positions = self._positions(indicator)
        with self._lock:
            return all((self._bytes[pos // 8] & (1 << (pos % 8))) != 0 for pos in positions)

    def union(self, other: SaltedBloomFilter) -> SaltedBloomFilter:
        if self.bit_size != other.bit_size or self.num_hashes != other.num_hashes or self.salt != other.salt:
            raise ValueError("Incompatible Bloom filter parameters for union")
        merged = SaltedBloomFilter(bit_size=self.bit_size, num_hashes=self.num_hashes, salt=self.salt)
        with self._lock, other._lock:
            for i in range(len(self._bytes)):
                merged._bytes[i] = self._bytes[i] | other._bytes[i]
        return merged

    def to_base64(self) -> str:
        with self._lock:
            return base64.b64encode(bytes(self._bytes)).decode("ascii")


class KAnonymityBucketIndex:
    """K-anonymity 5-hex-char SHA-256 prefix bucket index for private indicator queries."""

    def __init__(self, salt: str = "kshemos-mesh-v1") -> None:
        self.salt = salt
        self._lock = threading.Lock()
        self._buckets: dict[str, set[str]] = {}

    def add_indicator(self, indicator: str) -> str:
        digest = hashlib.sha256(f"{self.salt}:{indicator.strip().lower()}".encode("utf-8")).hexdigest()
        prefix, suffix = digest[:5], digest[5:]
        with self._lock:
            self._buckets.setdefault(prefix, set()).add(suffix)
        return prefix

    def query_prefix(self, prefix: str) -> list[str]:
        p = prefix.strip().lower()[:5]
        with self._lock:
            return sorted(self._buckets.get(p, set()))


regional_bloom = SaltedBloomFilter()
k_anon_index = KAnonymityBucketIndex()


def export_threat_bloom_filter() -> dict:
    """
    Serialize active phishing domains and flagged VPAs into a base64-encoded
    Bloom filter bitset with version metadata and ETag.
    """
    bf = SaltedBloomFilter(bit_size=2048, num_hashes=4, salt="kshemos-mesh-v1")
    seed_indicators = [
        "onlinesbi-verification-kyc.xyz",
        "hdfc-secure-auth-login.top",
        "myaadhaar-update-portal.online",
        "echallan-parivahan-pay.vip",
        "customs.refund.desk@okicici",
        "cbi.bail.escrow@ybl",
    ]
    for ind in seed_indicators:
        bf.add(ind)

    b64 = bf.to_base64()
    etag = hashlib.sha256(b64.encode("ascii")).hexdigest()[:16]
    return {
        "version": "1.0.0",
        "bit_size": bf.bit_size,
        "num_hashes": bf.num_hashes,
        "salt": bf.salt,
        "indicator_count": len(seed_indicators),
        "bitset_base64": b64,
        "etag": f'"{etag}"',
    }
