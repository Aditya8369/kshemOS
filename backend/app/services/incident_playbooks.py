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

