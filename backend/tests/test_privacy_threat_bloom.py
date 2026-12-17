"""Tests for salted Bloom filter union and k-anonymity prefix bucket sharing."""

import hashlib

from app.services.privacy_threat_bloom import KAnonymityBucketIndex, SaltedBloomFilter


def test_bloom_filter_zero_false_negatives_and_union():
    b1 = SaltedBloomFilter(bit_size=1024, num_hashes=4)
    b2 = SaltedBloomFilter(bit_size=1024, num_hashes=4)
    b1.add("+919876543210")
    b2.add("scammer@okicici")

    merged = b1.union(b2)
    assert merged.might_contain("+919876543210") is True
    assert merged.might_contain("scammer@okicici") is True
    assert merged.might_contain("unrelated@ybl") is False


def test_k_anonymity_prefix_query_matches_suffix_without_raw_pii():
    idx = KAnonymityBucketIndex(salt="s1")
    prefix = idx.add_indicator("+919876543210")
    digest = hashlib.sha256(b"s1:+919876543210").hexdigest()
    assert prefix == digest[:5]
    suffixes = idx.query_prefix(prefix)
    assert digest[5:] in suffixes
