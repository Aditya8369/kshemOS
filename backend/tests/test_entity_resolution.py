"""Tests for cross-channel entity normalization, fuzzy matching, and Union-Find clustering."""

from app.services.entity_resolution import jaro_winkler_similarity, resolve_entities


def test_transitive_union_find_clustering_across_channels():
    records = [
        {"report_id": "R1", "phone": "98765-43210", "vpa": "Fraud@OKICICI", "name": "Ramesh Kumar"},
        {"report_id": "R2", "phone": "+91 9876543210", "account": "1234567890", "ifsc": "sbin0001234"},
        {"report_id": "R3", "account": "1234567890", "ifsc": "SBIN0001234", "name": "Ramesh Kumaar"},
        {"report_id": "R4", "phone": "9111122233", "vpa": "other@ybl", "name": "Unrelated Person"},
    ]
    res = resolve_entities(records)
    assert res["cluster_count"] == 2
    assert ["R1", "R2", "R3"] in res["clusters"]
    assert ["R4"] in res["clusters"]


def test_jaro_winkler_similarity_bounds():
    assert jaro_winkler_similarity("Ramesh Kumar", "Ramesh Kumar") == 1.0
    assert jaro_winkler_similarity("Ramesh Kumar", "Ramesh Kumaar") >= 0.9
