import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.routers.disaster_recovery import router  # noqa: E402
from app.services.disaster_recovery import DisasterRecoveryService  # noqa: E402


def test_checksum_verification_and_restore_drill_blocks_corrupted_backup():
    svc = DisasterRecoveryService()
    payload = {"cases": [1, 2, 3], "version": 1}
    manifest = svc.create_backup_manifest(
        store_id="cases_db",
        schema_version="v1",
        dependencies=[],
        record_count=3,
        payload_digest_input=payload,
        actor_id="op-1",
        actor_role="operator",
    )
    bid = manifest["backup_id"]

    # Valid drill passes in isolated namespace
    ok_drill = svc.run_restore_drill(
        backup_ids=[bid],
        payload_inputs={bid: payload},
        expected_record_counts={bid: 3},
        operator_id="op-1",
        operator_role="operator",
    )
    assert ok_drill["status"] == "passed"
    assert ok_drill["production_modified"] is False
    assert ok_drill["isolated_namespace"].startswith("isolated-drill-")

    # Corrupted payload fails verification and blocks restore
    bad_ver = svc.verify_backup_checksum(
        backup_id=bid,
        payload_digest_input={"cases": [1, 2, 999], "version": 1},
    )
    assert bad_ver["valid"] is False
    assert bad_ver["restore_eligible"] is False

    blocked_restore = svc.execute_isolated_restore(
        backup_ids=[bid],
        operator_id="op-1",
        operator_role="operator",
        approved_by="cmd-1",
    )
    assert blocked_restore["status"] == "failed"
    assert "Corrupted or unverified" in blocked_restore["error"]


def test_recovery_api_drill_and_verify_endpoints():
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    headers = {"x-actor-id": "op-api", "x-actor-role": "operator"}
    payload = {"records": ["a", "b"]}
    created = client.post(
        "/api/recovery/backups",
        headers=headers,
        json={
            "store_id": "vault_db",
            "schema_version": "v2",
            "dependencies": [],
            "record_count": 2,
            "payload_digest_input": payload,
        },
    )
    assert created.status_code == 200
    bid = created.json()["backup_id"]

    ver_ok = client.post(
        f"/api/recovery/backups/{bid}/verify",
        json={"payload_digest_input": payload},
    )
    assert ver_ok.status_code == 200
    assert ver_ok.json()["valid"] is True

    drill = client.post(
        "/api/recovery/drill",
        headers=headers,
        json={
            "backup_ids": [bid],
            "payload_inputs": {bid: payload},
            "expected_record_counts": {bid: 2},
        },
    )
    assert drill.status_code == 200
    assert drill.json()["status"] == "passed"
