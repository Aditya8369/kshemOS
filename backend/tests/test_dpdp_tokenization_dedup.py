"""Regression tests for #1017: dpdp_sanitization tokenization helper deduplication."""
import ast
from collections import Counter
from pathlib import Path
import py_compile
import sys

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import dpdp_retention, dpdp_sanitization


def test_dpdp_sanitization_has_no_duplicate_top_level_functions():
    path = BACKEND_ROOT / "app" / "services" / "dpdp_sanitization.py"
    py_compile.compile(str(path), doraise=True)
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    counts = Counter(
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    )
    duplicates = {name: count for name, count in counts.items() if count > 1}
    assert duplicates == {}, f"Duplicate definitions found: {duplicates}"


def test_detokenize_uses_dpdp_audit_log_and_returns_audit_transaction_id(monkeypatch):
    dpdp_sanitization.reset()
    fake_vault = {}

    monkeypatch.setattr(
        dpdp_retention,
        "store_pii_token_mapping",
        lambda token, raw_value: fake_vault.__setitem__(token, raw_value),
    )
    monkeypatch.setattr(
        dpdp_retention,
        "retrieve_pii_token_mapping",
        lambda token: fake_vault.get(token),
    )

    tokenized = dpdp_sanitization.tokenize_pii_with_vault("Call 9876543210 regarding case")
    assert tokenized["tokens_count"] >= 1

    restored = dpdp_sanitization.detokenize_pii_text(
        tokenized["tokenized_text"],
        actor_id="OFF-SUP-1",
        actor_role="supervisor",
        reason="Verified case review",
    )

    assert "9876543210" in restored["detokenized_text"]
    assert restored["restored_tokens_count"] >= 1
    assert restored["audit_transaction_id"].startswith("DPDP-AUDIT-")
    trail = dpdp_sanitization.get_dpdp_audit_trail()
    assert any(entry["audit_id"] == restored["audit_transaction_id"] for entry in trail)
    dpdp_sanitization.reset()
