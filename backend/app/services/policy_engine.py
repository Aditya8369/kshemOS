from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from app.services import audit

POLICY_PATH = Path(__file__).resolve().parents[2] / "config" / "policies.json"


@dataclass(frozen=True)
class PolicySubject:
    id: str
    role: str
    tenant_id: str | None = None
    jurisdictions: frozenset[str] = frozenset()
    case_ids: frozenset[str] = frozenset()


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reason_code: str
    policy_version: str
    evaluation_id: str = ""
    trace: dict[str, Any] = field(default_factory=dict)


class PolicyValidationError(ValueError):
    pass


class PolicyEngine:
    def __init__(self, path: Path = POLICY_PATH):
        self.path = path
        self.lock = threading.RLock()
        self.previous = None
        self.traces: dict[str, dict[str, Any]] = {}
        self.active = self._load()

    @staticmethod
    def validate(data):
        if not isinstance(data, dict):
            raise PolicyValidationError("Invalid policy document")

        if set(data) != {"version", "rules"}:
            raise PolicyValidationError("Unknown or missing policy fields")

        version = data.get("version")
        if not isinstance(version, str) or not version.strip():
            raise PolicyValidationError("Missing policy version")

        rules = data.get("rules")
        if not isinstance(rules, list):
            raise PolicyValidationError("Rules must be a list")

        flags = {
            "same_tenant", "owner_only", "jurisdiction_scope",
            "case_scope", "second_reviewer",
        }
        allowed_fields = {"resource", "action", "roles", "priority"} | flags

        seen_operations = set()

        for rule in rules:
            if not isinstance(rule, dict):
                raise PolicyValidationError("Invalid rule")

            if not {"resource", "action", "roles"}.issubset(rule):
                raise PolicyValidationError("Missing required rule fields")

            if not set(rule).issubset(allowed_fields):
                raise PolicyValidationError("Unknown policy rule fields")

            resource = rule["resource"]
            action = rule["action"]
            roles = rule["roles"]

            operation = (resource, action)
            if operation in seen_operations:
                raise PolicyValidationError(
                    f"Duplicate policy rule: {resource}.{action}"
                )
            seen_operations.add(operation)

            if (
                not isinstance(resource, str)
                or not resource.strip()
                or resource != resource.strip()
            ):
                raise PolicyValidationError("Invalid resource")

            if (
                not isinstance(action, str)
                or not action.strip()
                or action != action.strip()
            ):
                raise PolicyValidationError("Invalid action")

            if (
                not isinstance(roles, list)
                or not roles
                or not all(
                    isinstance(role, str) and role.strip()
                    and role == role.strip()
                    for role in roles
                )
                or len(roles) != len(set(roles))
            ):
                raise PolicyValidationError("Invalid roles")

            for flag in flags:
                if flag in rule and not isinstance(rule[flag], bool):
                    raise PolicyValidationError(f"Invalid {flag}")

            if "priority" in rule and (
                isinstance(rule["priority"], bool)
                or not isinstance(rule["priority"], int)
            ):
                raise PolicyValidationError("Invalid priority")

        return data

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            return self.validate(data)
        except (OSError, json.JSONDecodeError) as exc:
            raise PolicyValidationError("Could not load policy file") from exc

    @property
    def version(self):
        with self.lock:
            return self.active["version"]

    @staticmethod
    def _explain_reason(reason: str) -> str:
        explanations = {
            "allowed": "The subject satisfies all applicable policy conditions.",
            "role_not_allowed": "The subject's role is not permitted for this operation.",
            "tenant_mismatch": "The resource does not belong to the subject's tenant.",
            "not_resource_owner": "The subject is not the owner of this resource.",
            "jurisdiction_mismatch": "The resource is outside the subject's jurisdiction.",
            "case_scope_mismatch": "The subject does not have access to this case.",
            "independent_reviewer_required": "A different reviewer is required.",
            "no_matching_policy": "No applicable policy rule was found.",
        }
        return explanations.get(
            reason,
            "The request was denied by the policy engine.",
        )

    def evaluate(
        self,
        subject: PolicySubject,
        action: str,
        resource_type: str,
        resource: Mapping[str, Any] | None = None,
        context: Mapping[str, Any] | None = None,
        *,
        audit_event: bool = True,
    ) -> PolicyDecision:
        resource = resource or {}
        context = context or {}

        with self.lock:
            policy = self.active
            rules = sorted(
                enumerate(policy["rules"]),
                key=lambda entry: (-entry[1].get("priority", 0), entry[0]),
            )

        evaluation_id = str(uuid.uuid4())
        rule_traces = []
        selected_rule = None

        for index, rule in rules:
            applies = (
                rule["resource"] == resource_type
                and rule["action"] == action
            )
            entry = {
                "rule_index": index,
                "priority": rule.get("priority", 0),
                "resource": rule["resource"],
                "action": rule["action"],
                "matched": False,
                "conditions": [],
            }

            if not applies:
                entry["reason_code"] = "operation_mismatch"
            else:
                selected_rule = rule
                role_match = subject.role in rule["roles"]
                entry["conditions"].append({
                    "condition": "role",
                    "matched": role_match,
                })
                allowed = role_match
                reason = "allowed" if allowed else "role_not_allowed"

                checks = [
                    ("same_tenant",
                     bool(subject.tenant_id)
                     and resource.get("tenant_id") == subject.tenant_id,
                     "tenant_mismatch"),
                    ("owner_only",
                     bool(resource.get("owner_id"))
                     and resource.get("owner_id") == subject.id,
                     "not_resource_owner"),
                    ("jurisdiction_scope",
                     bool(resource.get("jurisdiction"))
                     and resource.get("jurisdiction") in subject.jurisdictions,
                     "jurisdiction_mismatch"),
                    ("case_scope",
                     bool(resource.get("case_id"))
                     and resource.get("case_id") in subject.case_ids,
                     "case_scope_mismatch"),
                    ("second_reviewer",
                     bool(context.get("second_reviewer_id"))
                     and context.get("second_reviewer_id") != subject.id,
                     "independent_reviewer_required"),
                ]

                for flag, passed, failure_reason in checks:
                    if rule.get(flag):
                        entry["conditions"].append({
                            "condition": flag,
                            "matched": bool(passed),
                        })
                        if allowed and not passed:
                            allowed = False
                            reason = failure_reason

                entry["matched"] = bool(allowed)
                entry["reason_code"] = reason
                rule_traces.append(entry)
                break

            rule_traces.append(entry)

        if selected_rule is None:
            allowed = False
            reason = "no_matching_policy"

        trace = {
            "evaluation_id": evaluation_id,
            "policy_version": policy["version"],
            "action": action,
            "resource_type": resource_type,
            "decision": "allow" if allowed else "deny",
            "reason_code": reason,
            "explanation": self._explain_reason(reason),
            "rules_evaluated": rule_traces,
        }

        decision = PolicyDecision(
            allowed=allowed,
            reason_code=reason,
            policy_version=policy["version"],
            evaluation_id=evaluation_id,
            trace=trace,
        )

        with self.lock:
            self.traces[evaluation_id] = trace
            if len(self.traces) > 500:
                self.traces.pop(next(iter(self.traces)))

        if audit_event:
            audit.record_event(
                actor_id=subject.id or "anonymous",
                actor_role=subject.role,
                action=f"policy.{action}",
                resource_type=resource_type,
                outcome="success" if allowed else "denied",
                source="policy_engine",
                metadata={
                    "policy_version": decision.policy_version,
                    "reason_code": decision.reason_code,
                    "evaluation_id": evaluation_id,
                },
            )

        return decision

    def get_trace(self, evaluation_id: str) -> dict[str, Any] | None:
        # Traces contain condition outcomes, never raw resource or context values.
        with self.lock:
            return self.traces.get(evaluation_id)

    def simulate(self, *args, **kwargs):
        kwargs["audit_event"] = False
        return self.evaluate(*args, **kwargs)

    def reload(self):
        candidate = self._load()
        with self.lock:
            self.previous = self.active
            self.active = candidate
            return self.active["version"]

    def rollback(self):
        with self.lock:
            if self.previous is None:
                raise PolicyValidationError("No previous policy available")
            self.active, self.previous = self.previous, self.active
            return self.active["version"]


policy_engine = PolicyEngine()


def authorize_policy(principal, action, resource_type, resource=None, context=None):
    subject = PolicySubject(
        id=principal.subject,
        role=principal.role,
        tenant_id=principal.tenant_id,
        jurisdictions=frozenset(principal.jurisdictions),
        case_ids=frozenset(principal.case_ids),
    )
    return policy_engine.evaluate(
        subject, action, resource_type, resource, context
    )


def enforce_policy(principal, action, resource_type, resource=None, context=None):
    from fastapi import HTTPException

    decision = authorize_policy(
        principal,
        action,
        resource_type,
        resource=resource,
        context=context,
    )

    if not decision.allowed:
        raise HTTPException(
            status_code=403,
            detail="Access forbidden",
        )

    return decision


def create_decision_replay_snapshot(
    *,
    artifact_id: str,
    artifact_version: str,
    decision_input: dict[str, Any],
) -> dict[str, Any]:
    """Create a deterministic snapshot for reproducible decision replay."""
    if not artifact_id.strip() or not artifact_version.strip():
        raise ValueError("Artifact ID and version are required")

    normalized = json.dumps(
        decision_input,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return {
        "artifact_id": artifact_id,
        "artifact_version": artifact_version,
        "input_snapshot": normalized,
        "input_hash": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
    }


def compare_replay_outputs(
    original_output: dict[str, Any],
    replayed_output: dict[str, Any],
) -> dict[str, Any]:
    """Compare two decision outputs and report deterministic field drift."""
    original = deepcopy(original_output)
    replayed = deepcopy(replayed_output)

    original_json = json.dumps(original, sort_keys=True, separators=(",", ":"))
    replayed_json = json.dumps(replayed, sort_keys=True, separators=(",", ":"))

    changed_fields = sorted(
        key for key in set(original) | set(replayed)
        if original.get(key) != replayed.get(key)
        or (key in original) != (key in replayed)
    )

    return {
        "drift_detected": original_json != replayed_json,
        "changed_fields": changed_fields,
        "original_hash": hashlib.sha256(original_json.encode()).hexdigest(),
        "replayed_hash": hashlib.sha256(replayed_json.encode()).hexdigest(),
    }