"""Tests for durable single-use evidence upload links, CAS quota enforcement & zero-token audit."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from app.services.evidence_upload_link_ledger import EvidenceUploadLinkLedger, UploadLinkError


def test_single_use_link_atomic_race_and_zero_token_audit(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'upl.db'}"
    l1 = EvidenceUploadLinkLedger(database_url=db_url)
    created = l1.create_link(case_id="CASE-42", max_uses=1, ttl_minutes=30, actor_id="off-1")
    token = created["token_once"]
    link_id = created["link_id"]

    def attempt():
        try:
            l1.consume_link(raw_token=token)
            return "ok"
        except UploadLinkError:
            return "denied"

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(6)))
    assert outcomes.count("ok") == 1
    assert outcomes.count("denied") == 5

    # Restart simulation: token remains exhausted and raw token never appears in events.
    l2 = EvidenceUploadLinkLedger(database_url=db_url)
    with pytest.raises(UploadLinkError, match="quota"):
        l2.consume_link(raw_token=token)

    events = l2.list_events(link_id)
    assert token not in str(events)
    assert any(e["event_type"] == "QUOTA_EXCEEDED" for e in events)


def test_expiry_and_revocation_fail_closed(tmp_path):
    l = EvidenceUploadLinkLedger(database_url=f"sqlite:///{tmp_path / 'upl_exp.db'}")
    t0 = datetime.now(timezone.utc)
    c1 = l.create_link(case_id="CASE-1", max_uses=3, ttl_minutes=10, now=t0)
    with pytest.raises(UploadLinkError, match="expired"):
        l.consume_link(raw_token=c1["token_once"], now=t0 + timedelta(minutes=11))

    c2 = l.create_link(case_id="CASE-1", max_uses=3, ttl_minutes=60, now=t0)
    l.revoke_link(link_id=c2["link_id"], actor_id="cmd-1", reason="compromised")
    with pytest.raises(UploadLinkError, match="revoked"):
        l.consume_link(raw_token=c2["token_once"], now=t0 + timedelta(minutes=1))
