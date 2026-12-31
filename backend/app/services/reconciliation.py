"""Configurable data consistency reconciliation service."""

from __future__ import annotations

import copy
from typing import Any

from app.services import audit


class ReconciliationError(ValueError):
    """Raised when reconciliation rules or inputs are invalid."""


class DataConsistencyReconciler:
    """Detect and optionally repair configured data consistency violations."""

    def __init__(self, rules: list[dict[str, Any]]) -> None:
        self.rules = copy.deepcopy(rules)

    def reconcile(
        self,
        records: dict[str, list[dict[str, Any]]],
        *,
        dry_run: bool = True,
        actor_id: str = "system",
    ) -> dict[str, Any]:
        if not isinstance(records, dict):
            raise ReconciliationError("Records must be a table-to-records mapping")

        if not isinstance(dry_run, bool):
            raise ReconciliationError("dry_run must be a boolean")

        working = copy.deepcopy(records) if dry_run else records
        violations: list[dict[str, Any]] = []
        repaired: list[dict[str, Any]] = []
        unresolved: list[dict[str, Any]] = []

        for rule in self.rules:
            kind = rule.get("type")
            if kind == "foreign_key":
                found = self._check_foreign_key(working, rule)
            elif kind == "status_transition":
                found = self._check_status_transition(working, rule)
            else:
                raise ReconciliationError(f"Unsupported rule type: {kind}")

            for violation in found:
                violations.append(violation)
                repair = rule.get("repair")

                if dry_run or not repair:
                    unresolved.append(violation)
                    continue

                table = violation["table"]
                row = working[table][violation["record_index"]]
                field = repair.get("field")
                if not isinstance(field, str) or not field:
                    raise ReconciliationError("Repair field must be configured")

                row[field] = copy.deepcopy(repair.get("value"))
                repaired.append(violation)

                audit.record_event(
                    actor_id=actor_id,
                    action="data_consistency.repair",
                    resource_type="database_record",
                    resource_id=str(row.get("id", violation["record_index"])),
                    outcome="success",
                    source="data_reconciliation",
                    metadata={
                        "rule": violation["rule"],
                        "table": table,
                        "field": field,
                    },
                )

        return {
            "dry_run": dry_run,
            "total_violations": len(violations),
            "repaired_count": len(repaired),
            "unresolved_count": len(unresolved),
            "violations": violations,
            "repaired": repaired,
            "unresolved": unresolved,
        }

    @staticmethod
    def _check_foreign_key(
        records: dict[str, list[dict[str, Any]]],
        rule: dict[str, Any],
    ) -> list[dict[str, Any]]:
        table = rule.get("table")
        parent_table = rule.get("references_table")
        field = rule.get("field")
        parent_field = rule.get("references_field", "id")

        if not all(isinstance(value, str) and value for value in (
            table, parent_table, field, parent_field
        )):
            raise ReconciliationError("Invalid foreign-key rule configuration")

        if table not in records or parent_table not in records:
            raise ReconciliationError("Referenced table is missing")

        valid_values = {
            row.get(parent_field) for row in records[parent_table]
        }

        violations = []
        for index, row in enumerate(records[table]):
            value = row.get(field)
            if value is not None and value not in valid_values:
                violations.append({
                    "rule": rule.get("name", "foreign_key_check"),
                    "type": "foreign_key",
                    "table": table,
                    "record_index": index,
                    "field": field,
                    "reason": "Referenced record does not exist",
                })

        return violations

    @staticmethod
    def _check_status_transition(
        records: dict[str, list[dict[str, Any]]],
        rule: dict[str, Any],
    ) -> list[dict[str, Any]]:
        table = rule.get("table")
        field = rule.get("field", "status")
        previous_field = rule.get("previous_field", "previous_status")
        transitions = rule.get("allowed_transitions")

        if not isinstance(table, str) or table not in records:
            raise ReconciliationError("Invalid status rule table")

        if not isinstance(transitions, dict):
            raise ReconciliationError("Allowed transitions must be a mapping")

        violations = []
        for index, row in enumerate(records[table]):
            previous = row.get(previous_field)
            current = row.get(field)

            if previous is None or current is None:
                continue

            allowed = transitions.get(previous, [])
            if current not in allowed:
                violations.append({
                    "rule": rule.get("name", "status_transition_check"),
                    "type": "status_transition",
                    "table": table,
                    "record_index": index,
                    "field": field,
                    "reason": "Invalid status transition",
                })

        return violations
