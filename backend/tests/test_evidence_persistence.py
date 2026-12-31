"""Tests for PR2: durable database persistence, CAS storage, concurrency, recovery, and migrations."""

from __future__ import annotations

import hashlib
import importlib
import multiprocessing
import os
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import delete, inspect, select
from sqlalchemy.exc import IntegrityError, OperationalError

from app.services import evidence as evidence_service
from app.services import evidence_storage
from app.services import persistence


def _worker_ingest_identical(
    db_url: str, storage_dir: str, payload: bytes, worker_idx: int, barrier, out_queue
) -> None:
    os.environ["PERSISTENCE_BACKEND"] = "sqlite"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_DIR"] = storage_dir
    persistence.reset_engine_cache()
    evidence_service.set_blob_store(None)
    barrier.wait(timeout=15)
    try:
        item = evidence_service.ingest_evidence(
            {
                "case_id": "CASE-MP-CONCURRENT",
                "incident_id": "INC-EVIDENCE-DELHI-01",
                "title": f"Concurrent Worker {worker_idx}",
                "file_name": f"concurrent_{worker_idx}.bin",
                "raw_content": payload,
                "officer_badge_id": f"OFF-MP-{worker_idx}",
            }
        )
        out_queue.put(("ok", (item["id"], item["sha256_hash"])))
    except Exception as exc:
        out_queue.put(("err", f"{type(exc).__name__}: {exc}"))


def _worker_append_custody(
    db_url: str, storage_dir: str, evidence_id: str, worker_idx: int, barrier, out_queue
) -> None:
    os.environ["PERSISTENCE_BACKEND"] = "sqlite"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_DIR"] = storage_dir
    persistence.reset_engine_cache()
    evidence_service.set_blob_store(None)
    barrier.wait(timeout=15)
    try:
        entry = evidence_service.log_custodial_action(
            evidence_id=evidence_id,
            action="PARALLEL_REVIEW",
            officer_badge_id=f"OFF-CUST-{worker_idx}",
            officer_name=f"Officer {worker_idx}",
            details=f"Concurrent custody check #{worker_idx}",
        )
        assert entry is not None
        out_queue.put(("ok", entry["log_id"]))
    except Exception as exc:
        out_queue.put(("err", f"{type(exc).__name__}: {exc}"))


def _worker_reconcile_with_grace(
    db_url: str, storage_dir: str, barrier, out_queue
) -> None:
    os.environ["PERSISTENCE_BACKEND"] = "sqlite"
    os.environ["DATABASE_URL"] = db_url
    os.environ["EVIDENCE_STORAGE_DIR"] = storage_dir
    persistence.reset_engine_cache()
    evidence_service.set_blob_store(None)
    barrier.wait(timeout=15)
    try:
        report = evidence_service.reconcile_evidence_storage(
            delete_orphaned_blobs=True,
            min_age_seconds=60.0,
        )
        out_queue.put(("ok", report))
    except Exception as exc:
        out_queue.put(("err", f"{type(exc).__name__}: {exc}"))


@pytest.fixture
def durable_env(tmp_path: Path, monkeypatch):
    """Configure an isolated SQLite database (migrated to Alembic head) and CAS blob directory."""
    db_file = tmp_path / "kshemos_pr2.db"
    blob_dir = tmp_path / "evidence_blobs"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("PERSISTENCE_BACKEND", "sqlite")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("EVIDENCE_STORAGE_DIR", str(blob_dir))

    persistence.reset_engine_cache()
    evidence_service.set_blob_store(None)
    persistence.init_db()
    evidence_service.reset(seed_defaults=False)

    yield {
        "db_file": db_file,
        "db_url": db_url,
        "blob_dir": blob_dir,
    }

    evidence_service.set_blob_store(None)
    evidence_service.reset(seed_defaults=False)
    persistence.reset_engine_cache()


def _base_payload(**overrides) -> dict:
    payload = {
        "case_id": "CASE-PR2-2026-01",
        "incident_id": "INC-EVIDENCE-DELHI-01",
        "title": "Durable Persistence Test Exhibit",
        "file_name": "exhibit.bin",
        "mime_type": "application/octet-stream",
        "category": "digital_arrest",
        "officer_badge_id": "OFF-PR2-01",
        "officer_name": "Inspector A. Rao",
    }
    payload.update(overrides)
    return payload


def test_alembic_upgrade_and_downgrade_evidence_persistence(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "alembic_migration_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]

    monkeypatch.setenv("DATABASE_URL", db_url)
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # Establish the baseline schema before applying newer migrations.
    command.upgrade(alembic_cfg, "0002_sync_operations")

    persistence.reset_engine_cache()
    engine = persistence.get_engine()

    def schema_snapshot():
        current_inspector = inspect(engine)
        snapshot = {}

        for table in sorted(
            set(current_inspector.get_table_names()) - {"alembic_version"}
        ):
            snapshot[table] = {
                "columns": tuple(
                    (col["name"], str(col["type"]), col["nullable"])
                    for col in current_inspector.get_columns(table)
                ),
                "indexes": tuple(sorted(
                    idx["name"] for idx in current_inspector.get_indexes(table)
                )),
                "foreign_keys": tuple(sorted(
                    (
                        fk["referred_table"],
                        tuple(fk["constrained_columns"] or []),
                        tuple(fk["referred_columns"] or []),
                    )
                    for fk in current_inspector.get_foreign_keys(table)
                )),
            }

        return snapshot

    baseline_schema = schema_snapshot()

    # Apply all migration branches.
    command.upgrade(alembic_cfg, "heads")

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"evidence_blobs", "evidence_records", "evidence_custody_events"}.issubset(tables)

    record_indexes = {idx["name"] for idx in inspector.get_indexes("evidence_records")}
    assert {
        "ix_evidence_records_case_id",
        "ix_evidence_records_incident_id",
        "ix_evidence_records_blob_sha256",
        "ix_evidence_records_category",
        "ix_evidence_records_ingested_at",
    }.issubset(record_indexes)

    fks = inspector.get_foreign_keys("evidence_records")
    assert any(fk["referred_table"] == "evidence_blobs" for fk in fks)
    custody_fks = inspector.get_foreign_keys("evidence_custody_events")
    assert any(fk["referred_table"] == "evidence_records" for fk in custody_fks)

    # Roll back and verify that the original schema is restored.
    command.downgrade(alembic_cfg, "0002_sync_operations")

    restored_schema = schema_snapshot()
    assert restored_schema == baseline_schema, (
        f"Schema mismatch after rollback: "
        f"expected={baseline_schema}, actual={restored_schema}"
    )

    tables_after_down = set(inspect(engine).get_table_names())
    assert "evidence_custody_events" not in tables_after_down
    assert "evidence_records" not in tables_after_down
    assert "evidence_blobs" not in tables_after_down
    assert "incidents" in tables_after_down
    assert "sync_operations" in tables_after_down

    # Verify that migrations can be applied again after rollback.
    command.upgrade(alembic_cfg, "heads")
    tables_after_reup = set(inspect(engine).get_table_names())
    assert {"evidence_blobs", "evidence_records", "evidence_custody_events"}.issubset(
        tables_after_reup
    )

    persistence.reset_engine_cache()
def test_evidence_and_custody_persist_across_application_restarts(durable_env):
    text_payload = "Section 63 BSA evidence â€” â‚¹12,50,000 extortion demand"
    expected_sha = hashlib.sha256(text_payload.encode("utf-8")).hexdigest()

    created = evidence_service.ingest_evidence(
        _base_payload(
            file_name="demand_note.txt",
            mime_type="text/plain",
            raw_content=text_payload,
            legal_hold=True,
            legal_hold_reason="High Court Writ Petition 2026",
            tags=["urgent", "extortion"],
            metadata={"channel": "whatsapp"},
        )
    )
    ev_id = created["id"]
    evidence_service.log_custodial_action(
        evidence_id=ev_id,
        action="FORENSIC_IMAGING",
        officer_badge_id="OFF-LAB-09",
        officer_name="Forensic Analyst",
        details="Bitwise image verified",
    )

    # Simulate complete process restart: clear in-memory dicts, drop cached SQLAlchemy engines,
    # and reload the evidence service module cleanly.
    evidence_service._evidence_store.clear()
    evidence_service._custodial_ledgers.clear()
    evidence_service._raw_payloads.clear()
    persistence.reset_engine_cache()
    reloaded = importlib.reload(evidence_service)

    loaded = reloaded.get_evidence(ev_id)
    assert loaded is not None
    assert loaded["id"] == ev_id
    assert loaded["sha256_hash"] == expected_sha
    assert loaded["legal_hold"] is True
    assert loaded["tags"] == ["urgent", "extortion"]
    assert loaded["metadata"] == {"channel": "whatsapp"}

    listed = reloaded.list_evidence(case_id="CASE-PR2-2026-01")
    assert [item["id"] for item in listed] == [ev_id]

    assert reloaded.get_evidence_bytes(ev_id) == text_payload.encode("utf-8")
    assert reloaded.get_evidence_content(ev_id) == text_payload

    ledger = reloaded.get_custodial_ledger(ev_id)
    assert [entry["action"] for entry in ledger] == [
        "INGESTION",
        "LEGAL_HOLD_APPLIED",
        "FORENSIC_IMAGING",
    ]

    verification = reloaded.verify_evidence_integrity(ev_id)
    assert verification["verified"] is True
    assert verification["sha256_match"] is True
    assert verification["custodial_ledger_intact"] is True
    assert verification["ledger_entries_verified"] == 3

    # Subsequent ingestion after restart allocates non-colliding ID and log_id.
    second = reloaded.ingest_evidence(
        _base_payload(file_name="follow_up.bin", raw_content=b"\x01\x02\x03follow-up")
    )
    assert second["id"] != ev_id
    second_ledger = reloaded.get_custodial_ledger(second["id"])
    assert second_ledger[0]["log_id"] != ledger[0]["log_id"]


def test_original_binary_retrieval_and_digest_consistency(durable_env):
    raw_bytes = bytes(range(256)) + b"\x00\xff\xfe\x89PNG\r\n"
    expected_sha = hashlib.sha256(raw_bytes).hexdigest()

    created = evidence_service.ingest_evidence(
        _base_payload(raw_content=memoryview(raw_bytes), sha256_hash=expected_sha.upper())
    )
    assert created["sha256_hash"] == expected_sha
    assert evidence_service.get_evidence_bytes(created["id"]) == raw_bytes
    assert evidence_service.get_evidence_content(created["id"]) == raw_bytes


def test_content_addressed_deduplication_and_distinct_blobs(durable_env):
    shared_payload = b"IDENTICAL-FORENSIC-SCREENSHOT-PAYLOAD-BYTES"
    other_payload = b"DIFFERENT-FORENSIC-SCREENSHOT-PAYLOAD-BYTES"
    shared_sha = hashlib.sha256(shared_payload).hexdigest()
    other_sha = hashlib.sha256(other_payload).hexdigest()

    first = evidence_service.ingest_evidence(
        _base_payload(case_id="CASE-DUP-1", file_name="copy1.png", raw_content=shared_payload)
    )
    second = evidence_service.ingest_evidence(
        _base_payload(case_id="CASE-DUP-2", file_name="copy2.png", raw_content=shared_payload)
    )
    third = evidence_service.ingest_evidence(
        _base_payload(case_id="CASE-DUP-3", file_name="other.png", raw_content=other_payload)
    )

    assert len({first["id"], second["id"], third["id"]}) == 3
    assert first["sha256_hash"] == shared_sha
    assert second["sha256_hash"] == shared_sha
    assert third["sha256_hash"] == other_sha

    blob_store = evidence_service.get_blob_store()
    assert blob_store.list_blob_hashes() == {shared_sha, other_sha}

    with persistence.get_session() as session:
        blobs = session.execute(select(persistence.EvidenceBlobRecord)).scalars().all()
        records = session.execute(select(persistence.EvidenceRecord)).scalars().all()
        assert len(blobs) == 2
        assert len(records) == 3

        # ON DELETE RESTRICT prevents deleting a referenced blob row.
        with pytest.raises(IntegrityError):
            session.execute(
                delete(persistence.EvidenceBlobRecord).where(
                    persistence.EvidenceBlobRecord.sha256 == shared_sha
                )
            )
            session.commit()
        session.rollback()


def test_custody_history_ordering_preserved_with_same_timestamps(durable_env, monkeypatch):
    fixed_ts = 1_765_000_000_123
    monkeypatch.setattr(evidence_service, "_now_ms", lambda: fixed_ts)

    item = evidence_service.ingest_evidence(
        _base_payload(raw_content="custody ordering check")
    )
    ev_id = item["id"]

    for idx, act in enumerate(["VIEW", "TRANSFER", "COURT_SUBMISSION", "REVIEW"]):
        evidence_service.log_custodial_action(
            evidence_id=ev_id,
            action=act,
            officer_badge_id=f"OFF-{idx}",
            officer_name=f"Officer {idx}",
            details=f"Step {idx}",
        )

    evidence_service.toggle_legal_hold(
        evidence_id=ev_id,
        legal_hold=True,
        reason="Preserve for trial",
        officer_badge_id="OFF-SUP",
    )

    persistence.reset_engine_cache()
    ledger = evidence_service.get_custodial_ledger(ev_id)
    assert [entry["action"] for entry in ledger] == [
        "INGESTION",
        "VIEW",
        "TRANSFER",
        "COURT_SUBMISSION",
        "REVIEW",
        "LEGAL_HOLD_APPLIED",
    ]
    assert evidence_service.verify_evidence_integrity(ev_id)["verified"] is True


def test_db_failure_rollback_cleanup_new_and_shared_blobs(durable_env):
    blob_store = evidence_service.get_blob_store()

    # Phase 1: DB commit failure on new blob -> zero DB rows and newly written blob cleaned up.
    new_bytes = b"TRANSIENT-NEW-BLOB-BYTES"
    new_sha = hashlib.sha256(new_bytes).hexdigest()
    original_get_session = evidence_service.get_session
    real_factory = persistence.get_session_factory()

    class _FailingCommitSession:
        def __init__(self):
            self._inner = real_factory()

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            self._inner.rollback()
            self._inner.close()
            return False

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def commit(self):
            raise OperationalError("COMMIT", {}, Exception("simulated commit crash"))

    evidence_service.get_session = lambda: _FailingCommitSession()
    try:
        with pytest.raises(OperationalError):
            evidence_service.ingest_evidence(_base_payload(raw_content=new_bytes))
    finally:
        evidence_service.get_session = original_get_session

    assert not blob_store.exists(new_sha)
    assert evidence_service.list_evidence() == []

    # Phase 2: Existing shared blob preserved if subsequent ingest fails DB constraint.
    shared_bytes = b"SHARED-EXISTING-BLOB-BYTES"
    shared_sha = hashlib.sha256(shared_bytes).hexdigest()
    first = evidence_service.ingest_evidence(_base_payload(raw_content=shared_bytes))

    with pytest.raises(IntegrityError):
        evidence_service.ingest_evidence(
            _base_payload(id=first["id"], raw_content=shared_bytes)
        )

    assert blob_store.exists(shared_sha)
    assert evidence_service.get_evidence_bytes(first["id"]) == shared_bytes
    assert evidence_service.verify_evidence_integrity(first["id"])["verified"] is True


def test_storage_failure_prevents_db_persistence(durable_env):
    class _FailingBlobStore(evidence_storage.LocalContentAddressedBlobStore):
        def put_bytes(self, sha256: str, content: bytes):
            raise evidence_storage.EvidenceStorageError("disk full during blob write")

    evidence_service.set_blob_store(_FailingBlobStore(durable_env["blob_dir"]))

    with pytest.raises(evidence_storage.EvidenceStorageError):
        evidence_service.ingest_evidence(_base_payload(raw_content=b"storage fail payload"))

    evidence_service.set_blob_store(None)
    assert evidence_service.list_evidence() == []
    with persistence.get_session() as session:
        assert session.execute(select(persistence.EvidenceBlobRecord)).all() == []
        assert session.execute(select(persistence.EvidenceCustodyEventRecord)).all() == []


def test_missing_and_corrupted_blobs_and_path_traversal_guard(durable_env):
    item_a = evidence_service.ingest_evidence(_base_payload(raw_content=b"item A bytes"))
    item_b = evidence_service.ingest_evidence(_base_payload(raw_content=b"item B bytes"))
    blob_store = evidence_service.get_blob_store()

    # Path traversal / non-hex keys must be rejected.
    with pytest.raises(ValueError):
        evidence_storage.validate_sha256_key("../../etc/passwd")

    # Corrupt blob A on disk.
    blob_store._blob_path(item_a["sha256_hash"]).write_bytes(b"TAMPERED-ON-DISK")
    with pytest.raises(evidence_storage.EvidenceBlobCorruptedError):
        evidence_service.get_evidence_bytes(item_a["id"])

    ver_a = evidence_service.verify_evidence_integrity(item_a["id"])
    assert ver_a["verified"] is False
    assert ver_a["sha256_match"] is False
    assert "FAILED" in ver_a["tamper_status"]

    # Delete blob B on disk.
    blob_store.delete_blob(item_b["sha256_hash"])
    with pytest.raises(evidence_storage.EvidenceBlobMissingError):
        evidence_service.get_evidence_bytes(item_b["id"])

    ver_b = evidence_service.verify_evidence_integrity(item_b["id"])
    assert ver_b["verified"] is False
    assert ver_b["sha256_match"] is False
    assert "missing" in ver_b["tamper_status"].lower()

    # Inaccessible blob (replaced with a directory) must fail safely.
    item_c = evidence_service.ingest_evidence(_base_payload(raw_content=b"item C bytes"))
    blob_store.delete_blob(item_c["sha256_hash"])
    blob_store._blob_path(item_c["sha256_hash"]).mkdir(parents=True, exist_ok=True)
    with pytest.raises(evidence_storage.EvidenceBlobAccessError):
        evidence_service.get_evidence_bytes(item_c["id"])

    ver_c = evidence_service.verify_evidence_integrity(item_c["id"])
    assert ver_c["verified"] is False
    assert ver_c["sha256_match"] is False
    assert "FAILED" in ver_c["tamper_status"]

    # Storage reconciliation flags corrupted/missing/inaccessible referenced blobs without crashing.
    audit_report = evidence_service.reconcile_evidence_storage(
        delete_orphaned_blobs=False,
        min_age_seconds=0.0,
    )
    assert item_a["id"] in audit_report["corrupted_blobs"]
    assert item_b["id"] in audit_report["missing_blobs"]
    assert item_c["id"] in audit_report["missing_blobs"]


def test_reconcile_grace_period_and_orphan_recovery(durable_env):
    referenced = evidence_service.ingest_evidence(
        _base_payload(raw_content=b"live referenced payload")
    )
    ref_sha = referenced["sha256_hash"]

    blob_store = evidence_service.get_blob_store()
    orphan_bytes = b"interrupted crash leftover blob"
    orphan_sha = hashlib.sha256(orphan_bytes).hexdigest()
    blob_store.put_bytes(orphan_sha, orphan_bytes)

    blob_store.tmp_dir.mkdir(parents=True, exist_ok=True)
    stale_tmp = blob_store.tmp_dir / f"{orphan_sha}.interrupted.tmp"
    stale_tmp.write_bytes(b"partial-write")

    # Grace period protects brand-new unreferenced blobs/staging files from premature deletion.
    grace_report = evidence_service.reconcile_evidence_storage(
        delete_orphaned_blobs=True,
        min_age_seconds=60.0,
    )
    assert orphan_sha in grace_report["skipped_grace_period_blobs"]
    assert grace_report["deleted_blob_files"] == []
    assert blob_store.exists(orphan_sha)
    assert stale_tmp.exists()

    # Age the orphan blob and staging file past the grace window and re-run cleanup.
    old_ts = time.time() - 300.0
    orphan_path = blob_store._blob_path(orphan_sha)
    os.utime(orphan_path, (old_ts, old_ts))
    os.utime(stale_tmp, (old_ts, old_ts))

    recovered = evidence_service.reconcile_evidence_storage(
        delete_orphaned_blobs=True,
        min_age_seconds=60.0,
    )
    assert recovered["orphaned_blob_files"] == [orphan_sha]
    assert recovered["deleted_blob_files"] == [orphan_sha]
    assert recovered["removed_temp_files"] == 1
    assert not blob_store.exists(orphan_sha)
    assert not stale_tmp.exists()
    assert blob_store.exists(ref_sha)
    assert evidence_service.get_evidence_bytes(referenced["id"]) == b"live referenced payload"


def test_concurrent_multiprocess_duplicate_uploads_and_custody_appends(durable_env):
    ctx = multiprocessing.get_context("spawn")
    worker_count = 4
    shared_payload = b"CONCURRENT-MULTIPROCESS-EVIDENCE-PAYLOAD"
    expected_sha = hashlib.sha256(shared_payload).hexdigest()

    # 1. Simultaneous duplicate-content uploads across worker processes + concurrent reconcile with grace period.
    barrier = ctx.Barrier(worker_count + 1)
    upload_queue = ctx.Queue()
    reconcile_queue = ctx.Queue()
    procs = [
        ctx.Process(
            target=_worker_ingest_identical,
            args=(durable_env["db_url"], str(durable_env["blob_dir"]), shared_payload, idx, barrier, upload_queue),
        )
        for idx in range(worker_count)
    ]
    reconcile_proc = ctx.Process(
        target=_worker_reconcile_with_grace,
        args=(durable_env["db_url"], str(durable_env["blob_dir"]), barrier, reconcile_queue),
    )
    for proc in (*procs, reconcile_proc):
        proc.start()
    for proc in (*procs, reconcile_proc):
        proc.join(timeout=30)
        assert proc.exitcode == 0

    uploaded = []
    for _ in range(worker_count):
        status, val = upload_queue.get(timeout=5)
        assert status == "ok", val
        uploaded.append(val)
    r_status, reconcile_report = reconcile_queue.get(timeout=5)
    assert r_status == "ok", reconcile_report

    assert len({ev_id for ev_id, _ in uploaded}) == worker_count
    assert all(sha == expected_sha for _, sha in uploaded)
    assert reconcile_report["deleted_blob_files"] == []
    assert evidence_service.get_blob_store().list_blob_hashes() == {expected_sha}

    target_ev_id = uploaded[0][0]
    assert evidence_service.get_evidence_bytes(target_ev_id) == shared_payload

    # 2. Simultaneous custody appends across worker processes preserve strict sequence ordering and intact chain.
    custody_barrier = ctx.Barrier(worker_count)
    custody_queue = ctx.Queue()
    custody_procs = [
        ctx.Process(
            target=_worker_append_custody,
            args=(durable_env["db_url"], str(durable_env["blob_dir"]), target_ev_id, idx, custody_barrier, custody_queue),
        )
        for idx in range(worker_count)
    ]
    for proc in custody_procs:
        proc.start()
    for proc in custody_procs:
        proc.join(timeout=30)
        assert proc.exitcode == 0

    log_ids = []
    for _ in range(worker_count):
        status, val = custody_queue.get(timeout=5)
        assert status == "ok", val
        log_ids.append(val)

    assert len(set(log_ids)) == worker_count
    ledger = evidence_service.get_custodial_ledger(target_ev_id)
    assert len(ledger) == 1 + worker_count
    assert ledger[0]["action"] == "INGESTION"
    assert all(entry["action"] == "PARALLEL_REVIEW" for entry in ledger[1:])
    assert evidence_service.verify_evidence_integrity(target_ev_id)["verified"] is True


def test_db_constraints_prevent_dangling_records_or_mismatched_hashes(durable_env):
    item = evidence_service.ingest_evidence(_base_payload(raw_content=b"constraint-check"))
    sha = item["sha256_hash"]

    with persistence.get_session() as session:
        missing_sha = "f" * 64
        session.add(
            persistence.EvidenceRecord(
                id="EVID-BAD-FK",
                case_id="CASE-1",
                incident_id=None,
                blob_sha256=missing_sha,
                title="Bad FK",
                file_name="bad.bin",
                file_size_bytes=1,
                sha256_hash=missing_sha,
                content_encoding="bytes",
                ingested_by="OFF-1",
                ingested_at=1000,
                retention_days=365,
                retention_until=2000,
                legal_hold=False,
                custodial_status="vaulted",
                rfc3161_token={"serial_number": "TSA-1", "timestamp_iso": "2026-01-01T00:00:00Z"},
                tags=[],
                metadata_json={},
                updated_at=1000,
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        session.add(
            persistence.EvidenceRecord(
                id="EVID-BAD-CHK",
                case_id="CASE-1",
                incident_id=None,
                blob_sha256=sha,
                title="Bad Check",
                file_name="badchk.bin",
                file_size_bytes=1,
                sha256_hash="0" * 64,
                content_encoding="bytes",
                ingested_by="OFF-1",
                ingested_at=1000,
                retention_days=365,
                retention_until=2000,
                legal_hold=False,
                custodial_status="vaulted",
                rfc3161_token={"serial_number": "TSA-1", "timestamp_iso": "2026-01-01T00:00:00Z"},
                tags=[],
                metadata_json={},
                updated_at=1000,
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_pr1_hash_integrity_and_workflows_in_db_mode(durable_env):
    blob_store = evidence_service.get_blob_store()

    with pytest.raises(evidence_service.EvidenceHashValidationError):
        evidence_service.ingest_evidence(
            _base_payload(raw_content="payload", sha256_hash="0" * 64)
        )

    with pytest.raises(evidence_service.EvidenceHashValidationError):
        evidence_service.ingest_evidence(_base_payload(sha256_fingerprint="a" * 64))

    with pytest.raises(ValueError):
        evidence_service.ingest_evidence(
            _base_payload(raw_content="one", raw_payload_content="two")
        )

    assert blob_store.list_blob_hashes() == set()
    assert evidence_service.list_evidence() == []

    # Verify view logging, retention policies, TSA bind/verify, and forensic bundle export.
    assert len(evidence_service.list_retention_policies()) >= 5

    created = evidence_service.ingest_evidence(
        _base_payload(
            raw_content="valid court payload",
            rfc3161_token=evidence_service.generate_rfc3161_token(
                hashlib.sha256(b"valid court payload").hexdigest(),
                1_765_000_000_000,
                force_offline=True,
            ),
        )
    )
    viewed = evidence_service.get_evidence(created["id"], log_view=True, officer_badge_id="OFF-VIEW")
    assert viewed is not None and viewed["id"] == created["id"]

    bound = evidence_service.bind_pending_tsa_timestamp(created["id"])
    assert bound["rfc3161_token"]["is_hardware_tsa"] is True
    tsa_ver = evidence_service.verify_tsa_certificate_chain(created["id"])
    assert tsa_ver["verification_status"] == "VERIFIED_VALID"

    bundle = evidence_service.generate_forensic_export_bundle("CASE-PR2-2026-01")
    assert bundle is not None
    assert bundle["tamper_verification_passed"] is True
    assert len(bundle["evidence_items"]) == 1


def test_router_api_compatibility_with_durable_persistence(durable_env):
    from app.models import CustodialActionRequest, EvidenceIngestRequest
    from app.routers import evidence as evidence_router
    from app.security import Principal
    from app.services import incidents

    incidents.reset()
    incidents.seed_sample_evidence_incidents()
    principal = Principal(
        role="supervisor",
        subject="OFF-SUP-DELHI",
        officer_id="OFF-SUP-DELHI",
        jurisdiction_id="JUR-DELHI-METRO",
        regions=("Central Zone",),
    )

    payload = "Router durable persistence exhibit"
    created = evidence_router.ingest_evidence(
        EvidenceIngestRequest(
            incident_id="INC-EVIDENCE-DELHI-01",
            case_id="CASE-ROUTER-PR2",
            title="Router DB Persistence",
            file_name="router.txt",
            raw_content=payload,
        ),
        principal=principal,
    )
    ev_id = created["id"]

    evidence_router.log_action(
        ev_id,
        CustodialActionRequest(
            action="COURT_FILING",
            officer_badge_id="OFF-SUP-DELHI",
            officer_name="Supervisor",
            details="Filed in Sessions Court",
        ),
        principal=principal,
    )

    persistence.reset_engine_cache()
    fetched = evidence_router.get_evidence(ev_id, principal=principal)
    assert fetched["sha256_hash"] == hashlib.sha256(payload.encode("utf-8")).hexdigest()
    ledger = evidence_router.get_custodial_ledger(ev_id, principal=principal)
    assert [e["action"] for e in ledger] == ["INGESTION", "COURT_FILING"]
    assert evidence_router.verify_integrity(ev_id, principal=principal)["verified"] is True


def test_reconcile_race_with_concurrent_reuse_of_old_orphan_blob(durable_env):
    shared_payload = b"OLD-AGED-ORPHAN-BLOB-REUSED-CONCURRENTLY"
    shared_sha = hashlib.sha256(shared_payload).hexdigest()
    blob_store = evidence_service.get_blob_store()

    # 1. Seed an aged (>300s) unreferenced orphan blob file and DB blob row.
    info = blob_store.put_bytes(shared_sha, shared_payload)
    old_epoch_sec = time.time() - 300.0
    old_ms = int(old_epoch_sec * 1000)
    with persistence.get_session() as session:
        session.add(
            persistence.EvidenceBlobRecord(
                sha256=shared_sha,
                size_bytes=info.size_bytes,
                storage_key=info.storage_key,
                created_at=old_ms,
            )
        )
        session.commit()
    os.utime(blob_store._blob_path(shared_sha), (old_epoch_sec, old_epoch_sec))

    # 2. Deterministic hook race: ingest finds existing blob (created_new=False), then
    # reconcile_evidence_storage() runs and deletes the old orphan before ingest enters DB commit.
    original_ensure = evidence_service.ensure_blob_row
    raced = {"triggered": False}

    def _racing_ensure_blob_row(session, **kwargs):
        if not raced["triggered"]:
            raced["triggered"] = True
            # Run reconcile while ingest thinks the blob already existed on disk.
            evidence_service.reconcile_evidence_storage(
                delete_orphaned_blobs=True,
                min_age_seconds=60.0,
            )
        return original_ensure(session, **kwargs)

    evidence_service.ensure_blob_row = _racing_ensure_blob_row
    try:
        created = evidence_service.ingest_evidence(
            _base_payload(raw_content=shared_payload, file_name="raced_reuse.bin")
        )
    finally:
        evidence_service.ensure_blob_row = original_ensure

    # Self-healing guarantee: DB record commits only with a verified disk blob present.
    assert evidence_service.get_evidence_bytes(created["id"]) == shared_payload
    assert evidence_service.verify_evidence_integrity(created["id"])["verified"] is True

    # 3. True multi-process race between aged-orphan reconcile and concurrent reuse ingest.
    evidence_service.reset(seed_defaults=False)
    info2 = blob_store.put_bytes(shared_sha, shared_payload)
    with persistence.get_session() as session:
        session.add(
            persistence.EvidenceBlobRecord(
                sha256=shared_sha,
                size_bytes=info2.size_bytes,
                storage_key=info2.storage_key,
                created_at=old_ms,
            )
        )
        session.commit()
    os.utime(blob_store._blob_path(shared_sha), (old_epoch_sec, old_epoch_sec))

    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(2)
    upload_queue = ctx.Queue()
    reconcile_queue = ctx.Queue()
    p_ingest = ctx.Process(
        target=_worker_ingest_identical,
        args=(durable_env["db_url"], str(durable_env["blob_dir"]), shared_payload, 0, barrier, upload_queue),
    )
    p_reconcile = ctx.Process(
        target=_worker_reconcile_with_grace,
        args=(durable_env["db_url"], str(durable_env["blob_dir"]), barrier, reconcile_queue),
    )
    p_ingest.start()
    p_reconcile.start()
    p_ingest.join(timeout=30)
    p_reconcile.join(timeout=30)
    assert p_ingest.exitcode == 0
    assert p_reconcile.exitcode == 0

    u_status, u_val = upload_queue.get(timeout=5)
    assert u_status == "ok", u_val
    r_status, _ = reconcile_queue.get(timeout=5)
    assert r_status == "ok"

    ev_id, sha = u_val
    assert sha == shared_sha
    assert evidence_service.get_evidence_bytes(ev_id) == shared_payload
    assert evidence_service.verify_evidence_integrity(ev_id)["verified"] is True


def test_engine_cache_evicts_and_disposes_stale_engines(tmp_path: Path, monkeypatch):
    persistence.reset_engine_cache()
    created_engines = []
    disposed_engines = []
    real_create = persistence._create_engine_for_url

    def _tracking_create(url: str):
        eng = real_create(url)
        orig_dispose = eng.dispose

        def _tracked_dispose():
            disposed_engines.append(eng)
            return orig_dispose()

        eng.dispose = _tracked_dispose  # type: ignore[method-assign]
        created_engines.append(eng)
        return eng

    monkeypatch.setattr(persistence, "_create_engine_for_url", _tracking_create)
    try:
        total_urls = persistence._ENGINE_CACHE_MAXSIZE + 2
        for idx in range(total_urls):
            db_url = f"sqlite:///{(tmp_path / f'cache_{idx}.db').as_posix()}"
            monkeypatch.setenv("PERSISTENCE_BACKEND", "sqlite")
            monkeypatch.setenv("DATABASE_URL", db_url)
            persistence.get_engine()

        assert len(persistence._engines_by_url) == persistence._ENGINE_CACHE_MAXSIZE
        assert len(disposed_engines) == 2
        assert disposed_engines == created_engines[:2]
    finally:
        persistence.reset_engine_cache()

    assert len(disposed_engines) == total_urls


def test_ensure_blob_row_generic_dialect_conflict_safe(durable_env, monkeypatch):
    sha = hashlib.sha256(b"generic-dialect-blob").hexdigest()
    key = evidence_service.get_blob_store().storage_key(sha)

    with persistence.get_session() as pre_session:
        pre_session.add(
            persistence.EvidenceBlobRecord(
                sha256=sha,
                size_bytes=20,
                storage_key=key,
                created_at=1000,
            )
        )
        pre_session.commit()

    with persistence.get_session() as session:
        # Force the generic non-postgres/non-sqlite fallback branch and simulate concurrent race
        # where initial session.get misses or hits IntegrityError inside savepoint.
        monkeypatch.setattr(session.bind.dialect, "name", "generic_sql")
        real_get = session.get
        monkeypatch.setattr(session, "get", lambda *args, **kwargs: None)
        locked = persistence.ensure_blob_row(
            session,
            sha256=sha,
            size_bytes=20,
            storage_key=key,
            created_at=2000,
        )
        monkeypatch.setattr(session, "get", real_get)
        assert locked.sha256 == sha
        session.commit()



def test_alembic_migration_graph_has_valid_dependencies():
    """Every migration must reference an existing parent revision."""
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / "alembic.ini"))
    script = ScriptDirectory.from_config(config)

    revisions = list(script.walk_revisions())
    revision_ids = {revision.revision for revision in revisions}

    assert len(revisions) == len(revision_ids), (
        "Duplicate Alembic migration revision IDs detected"
    )

    for revision in revisions:
        dependencies = revision.down_revision
        if dependencies is None:
            continue

        if isinstance(dependencies, str):
            dependencies = (dependencies,)

        missing = set(dependencies) - revision_ids

        assert not missing, (
            f"Migration {revision.revision} references "
            f"missing dependencies: {sorted(missing)}"
        )


