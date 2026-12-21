"""Incident response playbooks and workflow state transitions."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4


PLAYBOOK_VERSION = 1

PLAYBOOKS = {
    "phishing": {
        "name": "Phishing Response",
        "categories": ["phishing", "smishing"],
        "keywords": ["phishing", "fake login", "credential", "smishing"],
        "steps": [
            {"id": "identify", "title": "Identify phishing indicators", "mandatory": True, "approval_required": False},
            {"id": "preserve", "title": "Preserve message and evidence", "mandatory": True, "approval_required": False},
            {"id": "block", "title": "Request malicious domain blocking", "mandatory": True, "approval_required": True},
            {"id": "notify", "title": "Notify affected users", "mandatory": False, "approval_required": False},
        ],
    },
    "financial_fraud": {
        "name": "Financial Fraud Response",
        "categories": ["fraud_tx", "financial_fraud", "upi_fraud"],
        "keywords": ["fraud", "unauthorized transfer", "upi", "bank transfer"],
        "steps": [
            {"id": "verify", "title": "Verify reported transaction", "mandatory": True, "approval_required": False},
            {"id": "preserve", "title": "Preserve transaction evidence", "mandatory": True, "approval_required": False},
            {"id": "freeze", "title": "Request account or transaction freeze", "mandatory": True, "approval_required": True},
            {"id": "notify", "title": "Notify relevant financial institution", "mandatory": True, "approval_required": False},
        ],
    },
    "account_compromise": {
        "name": "Account Compromise Response",
        "categories": ["account_compromise", "credential_theft"],
        "keywords": ["account compromised", "account takeover", "stolen password", "otp theft"],
        "steps": [
            {"id": "verify", "title": "Verify account ownership", "mandatory": True, "approval_required": False},
            {"id": "sessions", "title": "Review active sessions", "mandatory": True, "approval_required": False},
            {"id": "revoke", "title": "Revoke compromised credentials", "mandatory": True, "approval_required": True},
            {"id": "recover", "title": "Coordinate secure account recovery", "mandatory": True, "approval_required": False},
        ],
    },
    "malicious_url": {
        "name": "Malicious URL Response",
        "categories": ["malicious_url", "url_abuse"],
        "keywords": ["malicious url", "suspicious link", "malware link", "fake website"],
        "steps": [
            {"id": "inspect", "title": "Inspect reported URL", "mandatory": True, "approval_required": False},
            {"id": "preserve", "title": "Preserve URL evidence", "mandatory": True, "approval_required": False},
            {"id": "block", "title": "Request URL blocking", "mandatory": True, "approval_required": True},
            {"id": "notify", "title": "Notify affected users", "mandatory": False, "approval_required": False},
        ],
    },
}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def identify_playbook(incident):
    category = str(incident.get("category", "")).lower().replace("-", "_")
    description = str(incident.get("description", "")).lower()

    for key, playbook in PLAYBOOKS.items():
        if category in playbook["categories"]:
            return key
        if any(keyword in description for keyword in playbook["keywords"]):
            return key

    return None


def create_workflow(incident, actor):
    playbook_id = identify_playbook(incident)

    if playbook_id is None:
        return None

    definition = PLAYBOOKS[playbook_id]
    timestamp = now_iso()

    return {
        "id": str(uuid4()),
        "incident_id": incident["id"],
        "playbook_id": playbook_id,
        "playbook_name": definition["name"],
        "playbook_version": PLAYBOOK_VERSION,
        "status": "active",
        "created_at": timestamp,
        "updated_at": timestamp,
        "created_by": actor,
        "history": [
            {"event": "workflow_created", "actor": actor, "timestamp": timestamp}
        ],
        "steps": [
            {
                **deepcopy(step),
                "status": "pending",
                "assigned_to": None,
                "completed_by": None,
                "completed_at": None,
                "approved_by": None,
                "approved_at": None,
            }
            for step in definition["steps"]
        ],
    }


def progress(workflow):
    steps = workflow["steps"]
    completed = sum(step["status"] == "completed" for step in steps)
    return {
        "total": len(steps),
        "completed": completed,
        "percentage": round(completed * 100 / len(steps)) if steps else 100,
    }


def _record(workflow, event, actor, step_id=None):
    workflow["history"].append({
        "event": event,
        "actor": actor,
        "step_id": step_id,
        "timestamp": now_iso(),
    })
    workflow["updated_at"] = now_iso()


def assign_step(workflow, step_id, assignee, actor):
    _ensure_active(workflow)
    step = _step(workflow, step_id)
    if not assignee.strip():
        raise ValueError("Assignee cannot be empty")
    step["assigned_to"] = assignee.strip()
    _record(workflow, "step_assigned", actor, step_id)
    return workflow


def complete_step(workflow, step_id, actor):
    _ensure_active(workflow)
    step = _step(workflow, step_id)

    if step["status"] == "completed":
        raise ValueError("Step is already completed")
    if step["approval_required"] and not step["approved_by"]:
        raise PermissionError("This step requires approval before completion")
    if step["approval_required"] and step["approved_by"] == actor:
        raise PermissionError("The approver cannot execute the same sensitive action")
    if step["assigned_to"] and step["assigned_to"] != actor:
        raise PermissionError("Only the assigned responder can complete this step")

    step["status"] = "completed"
    step["completed_by"] = actor
    step["completed_at"] = now_iso()
    _record(workflow, "step_completed", actor, step_id)

    if all(s["status"] == "completed" for s in workflow["steps"]):
        workflow["status"] = "completed"
        _record(workflow, "workflow_completed", actor)

    return workflow


def approve_step(workflow, step_id, actor):
    _ensure_active(workflow)
    step = _step(workflow, step_id)

    if not step["approval_required"]:
        raise ValueError("This step does not require approval")
    if step["status"] == "completed":
        raise ValueError("Completed steps cannot be approved again")

    step["approved_by"] = actor
    step["approved_at"] = now_iso()
    _record(workflow, "step_approved", actor, step_id)
    return workflow


def set_workflow_status(workflow, status, actor):
    if status not in ("paused", "active"):
        raise ValueError("Invalid workflow status")
    if workflow["status"] == "completed":
        raise ValueError("Completed workflows cannot be changed")
    if workflow["status"] == status:
        raise ValueError(f"Workflow is already {status}")

    workflow["status"] = status
    _record(workflow, f"workflow_{status}", actor)
    return workflow


def _ensure_active(workflow):
    if workflow["status"] != "active":
        raise ValueError("Workflow must be active to modify steps")


def _step(workflow, step_id):
    for step in workflow["steps"]:
        if step["id"] == step_id:
            return step
    raise KeyError("Workflow step not found")


"""Durable, versioned incident response playbook orchestration."""

import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from app.services import audit, incidents

_LOCK = threading.RLock()
_DB_PATH = Path(os.getenv(
    "KSHEMOS_PLAYBOOK_DB",
    str(Path(__file__).resolve().parents[2] / "data" / "incident_playbooks.sqlite3"),
))
_APPROVERS = {"supervisor", "commander", "command_officer", "admin"}
_STATUSES = {"triaged", "in_progress", "escalated", "resolved"}
_HIGH_IMPACT = {"escalated", "resolved"}


class PlaybookError(Exception):
    pass


class NotFound(PlaybookError):
    pass


class Conflict(PlaybookError):
    pass


class Invalid(PlaybookError):
    pass


def _connect():
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db():
    with _LOCK, _connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS playbooks (
            id TEXT NOT NULL,
            version INTEGER NOT NULL,
            incident_id TEXT NOT NULL,
            tenant_id TEXT,
            service_id TEXT,
            title TEXT NOT NULL,
            steps_json TEXT NOT NULL,
            created_by TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            PRIMARY KEY (id, version)
        );
        CREATE TABLE IF NOT EXISTS executions (
            id TEXT PRIMARY KEY,
            playbook_id TEXT NOT NULL,
            playbook_version INTEGER NOT NULL,
            incident_id TEXT NOT NULL,
            tenant_id TEXT,
            service_id TEXT,
            status TEXT NOT NULL,
            current_step INTEGER NOT NULL DEFAULT 0,
            created_by TEXT NOT NULL,
            dry_run INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            FOREIGN KEY (playbook_id, playbook_version)
              REFERENCES playbooks(id, version)
        );
        CREATE TABLE IF NOT EXISTS step_runs (
            execution_id TEXT NOT NULL,
            step_id TEXT NOT NULL,
            status TEXT NOT NULL,
            result_json TEXT,
            attempts INTEGER NOT NULL DEFAULT 0,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (execution_id, step_id),
            FOREIGN KEY (execution_id) REFERENCES executions(id)
        );
        CREATE TABLE IF NOT EXISTS approvals (
            execution_id TEXT NOT NULL,
            step_id TEXT NOT NULL,
            approver_id TEXT NOT NULL,
            approver_role TEXT NOT NULL,
            decision TEXT NOT NULL,
            decided_at INTEGER NOT NULL,
            playbook_version INTEGER NOT NULL,
            PRIMARY KEY (execution_id, step_id),
            FOREIGN KEY (execution_id) REFERENCES executions(id)
        );
        """)
        columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(step_runs)").fetchall()
        }
        migrations = {
            "assigned_to": "TEXT",
            "started_at": "INTEGER",
            "completed_at": "INTEGER",
            "explanation": "TEXT",
        }
        for name, column_type in migrations.items():
            if name not in columns:
                db.execute(
                    f"ALTER TABLE step_runs ADD COLUMN {name} {column_type}"
                )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_step_runs_execution "
            "ON step_runs(execution_id, updated_at)"
        )


def _now():
    return int(time.time() * 1000)


def _actor(principal):
    return principal.subject or principal.officer_id or "unknown"


def _scope(principal, row):
    if principal.role == "admin":
        return
    if row["tenant_id"] and principal.tenant_id != row["tenant_id"]:
        raise NotFound("Playbook not found")
    if row["service_id"] and principal.service_id != row["service_id"]:
        raise NotFound("Playbook not found")


def _validate_steps(steps):
    if not isinstance(steps, list) or not steps or len(steps) > 30:
        raise Invalid("steps must contain between 1 and 30 entries")
    clean = []
    seen = set()
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise Invalid("Each step must be an object")
        step_id = str(step.get("id", f"step-{index + 1}")).strip()
        action = step.get("action")
        if not step_id or step_id in seen:
            raise Invalid("Step IDs must be unique and non-empty")
        if action != "set_incident_status":
            raise Invalid(f"Unsupported action: {action}")
        params = step.get("params", {})
        if not isinstance(params, dict) or params.get("status") not in _STATUSES:
            raise Invalid("Invalid incident status action")
        seen.add(step_id)
        clean.append({
            "id": step_id,
            "action": action,
            "params": {"status": params["status"]},
            "requires_approval": (
                bool(step.get("requires_approval"))
                or params["status"] in _HIGH_IMPACT
            ),
        })
    return clean


def create_playbook(principal, incident_id, title, steps):
    clean = _validate_steps(steps)
    incident = incidents.find_incident(incident_id)
    if incident is None:
        raise NotFound("Incident not found")
    from app.security import require_incident_scope
    require_incident_scope(principal, incident)

    playbook_id = str(uuid.uuid4())
    now = _now()
    with _LOCK, _connect() as db:
        db.execute(
            """INSERT INTO playbooks
            (id, version, incident_id, tenant_id, service_id, title,
             steps_json, created_by, created_at)
            VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?)""",
            (
                playbook_id, incident_id, principal.tenant_id,
                principal.service_id, title, json.dumps(clean),
                _actor(principal), now,
            ),
        )
    audit.record_event(
        actor_id=_actor(principal), actor_role=principal.role,
        action="INCIDENT_PLAYBOOK_CREATED", resource_type="incident_playbook",
        resource_id=playbook_id,
        metadata={"incident_id": incident_id, "version": 1},
    )
    return get_playbook(principal, playbook_id)


def get_playbook(principal, playbook_id, version=None):
    with _connect() as db:
        if version is None:
            row = db.execute(
                "SELECT * FROM playbooks WHERE id=? ORDER BY version DESC LIMIT 1",
                (playbook_id,),
            ).fetchone()
        else:
            row = db.execute(
                "SELECT * FROM playbooks WHERE id=? AND version=?",
                (playbook_id, version),
            ).fetchone()
    if row is None:
        raise NotFound("Playbook not found")
    _scope(principal, row)
    incident = incidents.find_incident(row["incident_id"])
    if incident is None:
        raise NotFound("Incident not found")
    from app.security import require_incident_scope
    require_incident_scope(principal, incident)
    result = dict(row)
    result["steps"] = json.loads(result.pop("steps_json"))
    return result


def create_version(principal, playbook_id, title, steps):
    current = get_playbook(principal, playbook_id)
    clean = _validate_steps(steps)
    now = _now()
    version = current["version"] + 1
    with _LOCK, _connect() as db:
        db.execute(
            """INSERT INTO playbooks
            (id, version, incident_id, tenant_id, service_id, title,
             steps_json, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                playbook_id, version, current["incident_id"],
                current["tenant_id"], current["service_id"],
                title, json.dumps(clean), _actor(principal), now,
            ),
        )
    audit.record_event(
        actor_id=_actor(principal), actor_role=principal.role,
        action="INCIDENT_PLAYBOOK_VERSION_CREATED",
        resource_type="incident_playbook", resource_id=playbook_id,
        metadata={"version": version},
    )
    return get_playbook(principal, playbook_id, version)


def dry_run(principal, playbook_id, version=None):
    playbook = get_playbook(principal, playbook_id, version)
    return {
        "dry_run": True,
        "playbook_id": playbook_id,
        "version": playbook["version"],
        "incident_id": playbook["incident_id"],
        "steps": [
            {
                **step,
                "status": (
                    "approval_required"
                    if step["requires_approval"] else "ready"
                ),
            }
            for step in playbook["steps"]
        ],
        "side_effects": False,
    }


def start_execution(principal, playbook_id, version=None):
    plan = get_playbook(principal, playbook_id, version)
    now = _now()
    execution_id = str(uuid.uuid4())
    with _LOCK, _connect() as db:
        db.execute(
            """INSERT INTO executions
            (id, playbook_id, playbook_version, incident_id, tenant_id,
             service_id, status, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'running', ?, ?, ?)""",
            (
                execution_id, playbook_id, plan["version"],
                plan["incident_id"], plan["tenant_id"], plan["service_id"],
                _actor(principal), now, now,
            ),
        )
    audit.record_event(
        actor_id=_actor(principal), actor_role=principal.role,
        action="INCIDENT_PLAYBOOK_EXECUTION_STARTED",
        resource_type="incident_playbook_execution",
        resource_id=execution_id,
        metadata={"playbook_id": playbook_id, "version": plan["version"]},
    )
    return resume_execution(principal, execution_id)


def get_execution(principal, execution_id):
    with _connect() as db:
        row = db.execute(
            "SELECT * FROM executions WHERE id=?", (execution_id,)
        ).fetchone()
        if row is None:
            raise NotFound("Execution not found")
        _scope(principal, row)
        steps = db.execute(
            "SELECT * FROM step_runs WHERE execution_id=? ORDER BY rowid",
            (execution_id,),
        ).fetchall()
        approvals = db.execute(
            "SELECT * FROM approvals WHERE execution_id=?",
            (execution_id,),
        ).fetchall()
    result = dict(row)
    result["steps"] = [dict(item) for item in steps]
    result["approvals"] = [dict(item) for item in approvals]
    return result


def _execution_plan(principal, execution_id):
    execution = get_execution(principal, execution_id)
    plan = get_playbook(
        principal, execution["playbook_id"], execution["playbook_version"]
    )
    return execution, plan


def approve_execution_step(principal, execution_id, step_id, decision):
    if principal.role not in _APPROVERS:
        raise Invalid("An authorized supervisor or commander must approve")
    if decision not in {"approved", "rejected"}:
        raise Invalid("decision must be approved or rejected")
    execution, plan = _execution_plan(principal, execution_id)
    if _actor(principal) == execution["created_by"]:
        raise Invalid("The playbook creator cannot approve their own execution")
    step = next((s for s in plan["steps"] if s["id"] == step_id), None)
    if step is None or not step["requires_approval"]:
        raise Invalid("This step does not require approval")
    now = _now()
    with _LOCK, _connect() as db:
        existing = db.execute(
            "SELECT * FROM approvals WHERE execution_id=? AND step_id=?",
            (execution_id, step_id),
        ).fetchone()
        if existing:
            raise Conflict("This step already has an approval decision")
        db.execute(
            """INSERT INTO approvals
            (execution_id, step_id, approver_id, approver_role, decision,
             decided_at, playbook_version)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                execution_id, step_id, _actor(principal), principal.role,
                decision, now, execution["playbook_version"],
            ),
        )
    audit.record_event(
        actor_id=_actor(principal), actor_role=principal.role,
        action="INCIDENT_PLAYBOOK_STEP_APPROVAL",
        resource_type="incident_playbook_execution",
        resource_id=execution_id,
        metadata={"step_id": step_id, "decision": decision,
                  "version": execution["playbook_version"]},
    )
    if decision == "rejected":
        _set_execution_status(execution_id, "failed")
    return get_execution(principal, execution_id)


def _set_execution_status(execution_id, status):
    with _LOCK, _connect() as db:
        db.execute(
            "UPDATE executions SET status=?, updated_at=? WHERE id=?",
            (status, _now(), execution_id),
        )


def pause_execution(principal, execution_id):
    execution = get_execution(principal, execution_id)
    if execution["status"] not in {"running", "pending_approval"}:
        raise Conflict("Execution cannot be paused in its current state")
    _set_execution_status(execution_id, "paused")
    audit.record_event(
        actor_id=_actor(principal), actor_role=principal.role,
        action="INCIDENT_PLAYBOOK_PAUSED",
        resource_type="incident_playbook_execution", resource_id=execution_id,
    )
    return get_execution(principal, execution_id)


def cancel_execution(principal, execution_id):
    execution = get_execution(principal, execution_id)
    if execution["status"] in {"completed", "cancelled"}:
        raise Conflict("Execution is already terminal")
    _set_execution_status(execution_id, "cancelled")
    audit.record_event(
        actor_id=_actor(principal), actor_role=principal.role,
        action="INCIDENT_PLAYBOOK_CANCELLED",
        resource_type="incident_playbook_execution", resource_id=execution_id,
    )
    return get_execution(principal, execution_id)


def resume_execution(principal, execution_id):
    with _LOCK:
        execution, plan = _execution_plan(principal, execution_id)
        if execution["status"] in {"completed", "cancelled", "failed"}:
            raise Conflict("Execution is in a terminal state")
        if execution["status"] == "paused":
            _set_execution_status(execution_id, "running")

        for step in plan["steps"]:
            with _connect() as db:
                prior = db.execute(
                    "SELECT * FROM step_runs WHERE execution_id=? AND step_id=?",
                    (execution_id, step["id"]),
                ).fetchone()
                approval = db.execute(
                    "SELECT * FROM approvals WHERE execution_id=? AND step_id=?",
                    (execution_id, step["id"]),
                ).fetchone()

            if prior and prior["status"] == "completed":
                continue
            if prior and prior["status"] in {"failed", "skipped"}:
                continue
            if step["requires_approval"]:
                if approval is None:
                    _set_execution_status(execution_id, "pending_approval")
                    return get_execution(principal, execution_id)
                if approval["decision"] != "approved":
                    _set_execution_status(execution_id, "failed")
                    return get_execution(principal, execution_id)

            now = _now()
            with _connect() as db:
                db.execute(
                    """INSERT INTO step_runs
                    (execution_id, step_id, status, attempts, updated_at,
                     started_at, completed_at, explanation)
                    VALUES (?, ?, 'running', 1, ?, ?, NULL, NULL)
                    ON CONFLICT(execution_id, step_id) DO UPDATE SET
                    status='running', attempts=attempts+1, updated_at=?,
                    started_at=excluded.started_at, completed_at=NULL,
                    explanation=NULL""",
                    (execution_id, step["id"], now, now, now),
                )

            try:
                if step["action"] != "set_incident_status":
                    raise Invalid("Unsupported action")
                current = incidents.find_incident(execution["incident_id"])
                if current is None:
                    raise NotFound("Incident not found")
                from app.security import require_incident_scope
                require_incident_scope(principal, current)
                if not __import__("app.security", fromlist=["has_permission"]).has_permission(
                    principal, "incidents", "update"
                ):
                    raise Invalid("Incident update permission required")

                result = incidents.update_incident_idempotent_authorized(
                    principal,
                    execution["incident_id"],
                    {"status": step["params"]["status"]},
                    subject=_actor(principal),
                    operation_id=f"playbook:{execution_id}:{step['id']}",
                    expected_version=current.get("version"),
                )
                if result.get("status") != "applied":
                    raise Conflict(result.get("error") or "Incident update failed")
                result_data = {"status": "applied", "incident_status": step["params"]["status"]}
                step_status = "completed"
            except Exception as exc:
                result_data = {"error": str(exc)[:300]}
                step_status = "failed"

            with _connect() as db:
                db.execute(
                    """UPDATE step_runs
                    SET status=?, result_json=?, updated_at=?, completed_at=?
                    WHERE execution_id=? AND step_id=? AND status='running'""",
                    (
                        step_status, json.dumps(result_data), _now(), _now(),
                        execution_id, step["id"],
                    ),
                )
            audit.record_event(
                actor_id=_actor(principal), actor_role=principal.role,
                action="INCIDENT_PLAYBOOK_STEP_" + step_status.upper(),
                resource_type="incident_playbook_execution",
                resource_id=execution_id,
                outcome="success" if step_status == "completed" else "failure",
                metadata={"step_id": step["id"], "result": result_data,
                          "version": execution["playbook_version"]},
            )
            if step_status == "failed":
                _set_execution_status(execution_id, "failed")
                return get_execution(principal, execution_id)

        _set_execution_status(execution_id, "completed")
        return get_execution(principal, execution_id)


def assign_execution_step(principal, execution_id, step_id, assignee):
    """Assign an execution step to a responder."""
    assignee = str(assignee or "").strip()
    if not assignee or len(assignee) > 128:
        raise Invalid("A valid responder must be provided")
    if principal.role not in _APPROVERS:
        raise Invalid("Only supervisors and commanders can assign responders")

    execution, plan = _execution_plan(principal, execution_id)
    if execution["status"] in {"completed", "failed", "cancelled"}:
        raise Conflict("Cannot assign a step in a terminal execution")
    if not any(step["id"] == step_id for step in plan["steps"]):
        raise NotFound("Playbook step not found")

    now = _now()
    with _LOCK, _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """INSERT INTO step_runs
            (execution_id, step_id, status, attempts, updated_at, assigned_to)
            VALUES (?, ?, 'ready', 0, ?, ?)
            ON CONFLICT(execution_id, step_id) DO UPDATE SET
            assigned_to=excluded.assigned_to, updated_at=excluded.updated_at
            WHERE step_runs.status NOT IN ('completed', 'failed', 'skipped')""",
            (execution_id, step_id, now, assignee),
        )
        row = db.execute(
            "SELECT status, assigned_to FROM step_runs "
            "WHERE execution_id=? AND step_id=?",
            (execution_id, step_id),
        ).fetchone()
        if row is None or row["assigned_to"] != assignee:
            raise Conflict("Step assignment could not be updated")

    audit.record_event(
        actor_id=_actor(principal), actor_role=principal.role,
        action="INCIDENT_PLAYBOOK_STEP_ASSIGNED",
        resource_type="incident_playbook_execution",
        resource_id=execution_id,
        metadata={"step_id": step_id, "assignee": assignee},
    )
    return get_execution(principal, execution_id)


def skip_execution_step(principal, execution_id, step_id, explanation):
    """Mark a step skipped with a mandatory explanation."""
    explanation = str(explanation or "").strip()
    if not explanation or len(explanation) > 1000:
        raise Invalid("A skip explanation of 1-1000 characters is required")

    execution, plan = _execution_plan(principal, execution_id)
    if execution["status"] in {"completed", "failed", "cancelled"}:
        raise Conflict("Cannot skip a step in a terminal execution")
    if not any(step["id"] == step_id for step in plan["steps"]):
        raise NotFound("Playbook step not found")

    now = _now()
    with _LOCK, _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute(
            "SELECT status FROM step_runs WHERE execution_id=? AND step_id=?",
            (execution_id, step_id),
        ).fetchone()
        if prior and prior["status"] in {"completed", "failed", "skipped", "running"}:
            raise Conflict("Step cannot be skipped in its current state")
        db.execute(
            """INSERT INTO step_runs
            (execution_id, step_id, status, attempts, updated_at,
             started_at, completed_at, explanation)
            VALUES (?, ?, 'skipped', 0, ?, ?, ?, ?)
            ON CONFLICT(execution_id, step_id) DO UPDATE SET
            status='skipped', explanation=excluded.explanation,
            updated_at=excluded.updated_at, completed_at=excluded.completed_at
            WHERE step_runs.status IN ('ready', 'pending')""",
            (execution_id, step_id, now, now, now, explanation),
        )

    audit.record_event(
        actor_id=_actor(principal), actor_role=principal.role,
        action="INCIDENT_PLAYBOOK_STEP_SKIPPED",
        resource_type="incident_playbook_execution",
        resource_id=execution_id,
        metadata={"step_id": step_id, "explanation": explanation},
    )
    return get_execution(principal, execution_id)


def export_execution(principal, execution_id):
    """Return a complete audit-ready execution record."""
    execution, plan = _execution_plan(principal, execution_id)
    return {
        "export_type": "incident_playbook_execution",
        "exported_at": _now(),
        "execution": execution,
        "playbook": {
            "id": plan["id"],
            "version": plan["version"],
            "title": plan["title"],
            "steps": plan["steps"],
        },
        "audit_ready": True,
    }


init_db()

