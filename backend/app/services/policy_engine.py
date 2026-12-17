from __future__ import annotations

import json
import threading
from dataclasses import dataclass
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


class PolicyValidationError(ValueError):
    pass


class PolicyEngine:
    def __init__(self, path: Path = POLICY_PATH):
        self.path = path
        self.lock = threading.RLock()
        self.previous = None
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

        seen = set()
        flags = {
            "same_tenant", "owner_only", "jurisdiction_scope",
            "case_scope", "second_reviewer",
        }
        allowed_fields = {"resource", "action", "roles"} | flags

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

            key = (resource, action)
            if key in seen:
                raise PolicyValidationError("Duplicate policy rule")
            seen.add(key)

            for flag in flags:
                if flag in rule and not isinstance(rule[flag], bool):
                    raise PolicyValidationError(f"Invalid {flag}")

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

        rule = next(
            (
                item for item in policy["rules"]
                if item["resource"] == resource_type
                and item["action"] == action
            ),
            None,
        )

        allowed = False
        reason = "no_matching_policy"

        if rule:
            reason = "role_not_allowed"
            allowed = subject.role in rule["roles"]

            checks = [
                (
                    "same_tenant",
                    bool(subject.tenant_id)
                    and resource.get("tenant_id") == subject.tenant_id,
                    "tenant_mismatch",
                ),
                (
                    "owner_only",
                    bool(resource.get("owner_id"))
                    and resource.get("owner_id") == subject.id,
                    "not_resource_owner",
                ),
                (
                    "jurisdiction_scope",
                    bool(resource.get("jurisdiction"))
                    and resource.get("jurisdiction") in subject.jurisdictions,
                    "jurisdiction_mismatch",
                ),
                (
                    "case_scope",
                    bool(resource.get("case_id"))
                    and resource.get("case_id") in subject.case_ids,
                    "case_scope_mismatch",
                ),
                (
                    "second_reviewer",
                    bool(context.get("second_reviewer_id"))
                    and context.get("second_reviewer_id") != subject.id,
                    "independent_reviewer_required",
                ),
            ]

            for flag, passed, failure_reason in checks:
                if allowed and rule.get(flag):
                    allowed = passed
                    if not passed:
                        reason = failure_reason

            if allowed:
                reason = "allowed"

        decision = PolicyDecision(
            allowed=allowed,
            reason_code=reason,
            policy_version=policy["version"],
        )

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
            },
        )

        return decision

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
