"""Configurable security detection rules with safe matching and version history."""

from __future__ import annotations

import re
import threading
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


MAX_PATTERN_LENGTH = 256
MAX_TEXT_LENGTH = 20_000

SEVERITIES = {"low", "medium", "high", "critical"}
MATCH_TYPES = {"keyword", "phrase", "regex", "indicator"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_pattern(match_type: str, pattern: str) -> None:
    if match_type not in MATCH_TYPES:
        raise ValueError("Unsupported match type")
    if not pattern or not pattern.strip():
        raise ValueError("Pattern cannot be empty")
    if len(pattern) > MAX_PATTERN_LENGTH:
        raise ValueError("Pattern exceeds the maximum length")

    if match_type != "regex":
        return

    # Python's standard re engine has no execution timeout. Restrict regex
    # syntax to a conservative subset and cap both pattern and input sizes.
    unsafe = (
        r"\\[1-9]",                 # backreferences
        r"\(\?",                   # lookarounds / special groups
        r"\([^)]*[+*][^)]*\)[+*{]", # nested repetition
        r"(?:\*|\+|\?|\{\d+(?:,\d*)?\}){2,}",
    )
    if any(re.search(expression, pattern) for expression in unsafe):
        raise ValueError("Regex contains an unsafe construct")

    if pattern.count("|") > 8 or pattern.count("{") > 4:
        raise ValueError("Regex is too complex")

    try:
        re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"Invalid regex: {exc}") from exc


class DetectionRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    match_type: str
    pattern: str
    indicator_type: str | None = Field(default=None, max_length=50)
    incident_categories: list[str] = Field(default_factory=list, max_length=30)
    target_indicators: list[str] = Field(default_factory=list, max_length=30)
    severity: str = "medium"
    confidence: float = Field(default=0.8, ge=0, le=1)
    priority: int = Field(default=100, ge=0, le=10000)
    enabled: bool = False
    version: int = 1
    created_at: str = Field(default_factory=_now)
    updated_at: str = Field(default_factory=_now)
    modified_by: str = "system"

    @field_validator("match_type")
    @classmethod
    def validate_match_type(cls, value: str) -> str:
        if value not in MATCH_TYPES:
            raise ValueError("Unsupported match type")
        return value

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, value: str) -> str:
        if value not in SEVERITIES:
            raise ValueError("Unsupported severity")
        return value

    @field_validator("pattern")
    @classmethod
    def validate_rule_pattern(cls, value: str) -> str:
        return value


class RuleEngine:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._rules: dict[str, DetectionRule] = {}
        self._history: dict[str, list[dict[str, Any]]] = {}

    @staticmethod
    def _validate(rule: DetectionRule) -> None:
        validate_pattern(rule.match_type, rule.pattern)

    @staticmethod
    def _snapshot(rule: DetectionRule) -> dict[str, Any]:
        return rule.model_dump(mode="json")

    def create_rule(self, data: dict[str, Any], actor: str) -> DetectionRule:
        rule = DetectionRule(**data)
        self._validate(rule)
        rule.modified_by = actor

        with self._lock:
            if rule.id in self._rules:
                raise ValueError("Rule ID already exists")
            self._rules[rule.id] = rule
            self._history[rule.id] = [{
                "version": rule.version,
                "action": "created",
                "actor": actor,
                "timestamp": _now(),
                "snapshot": self._snapshot(rule),
            }]
            return rule.model_copy(deep=True)

    def list_rules(self, include_disabled: bool = True) -> list[DetectionRule]:
        with self._lock:
            rules = [
                rule.model_copy(deep=True)
                for rule in self._rules.values()
                if include_disabled or rule.enabled
            ]
        return sorted(rules, key=lambda item: (-item.priority, item.id))

    def get_rule(self, rule_id: str) -> DetectionRule:
        with self._lock:
            rule = self._rules.get(rule_id)
            if rule is None:
                raise KeyError("Rule not found")
            return rule.model_copy(deep=True)

    def update_rule(
        self, rule_id: str, changes: dict[str, Any], actor: str
    ) -> DetectionRule:
        with self._lock:
            current = self._rules.get(rule_id)
            if current is None:
                raise KeyError("Rule not found")

            protected = {"id", "version", "created_at", "updated_at"}
            if protected.intersection(changes):
                raise ValueError("System-managed fields cannot be changed")

            updated_data = current.model_dump()
            updated_data.update(changes)
            updated_data["version"] = current.version + 1
            updated_data["updated_at"] = _now()
            updated_data["modified_by"] = actor

            updated = DetectionRule(**updated_data)
            self._validate(updated)

            self._rules[rule_id] = updated
            self._history[rule_id].append({
                "version": updated.version,
                "action": "updated",
                "actor": actor,
                "timestamp": _now(),
                "snapshot": self._snapshot(updated),
            })
            return updated.model_copy(deep=True)

    def set_enabled(
        self, rule_id: str, enabled: bool, actor: str
    ) -> DetectionRule:
        if enabled:
            current = self.get_rule(rule_id)
            self._validate(current)
        return self.update_rule(rule_id, {"enabled": enabled}, actor)

    def test_rule(self, rule_id: str, sample: str) -> dict[str, Any]:
        if len(sample) > MAX_TEXT_LENGTH:
            raise ValueError("Sample exceeds the maximum length")

        rule = self.get_rule(rule_id)
        self._validate(rule)
        matched = self._matches(rule, sample)
        return {
            "rule_id": rule.id,
            "rule_version": rule.version,
            "matched": matched,
            "sample_length": len(sample),
        }

    @staticmethod
    def _matches(rule: DetectionRule, text: str) -> bool:
        pattern = rule.pattern
        if rule.match_type == "keyword":
            return re.search(
                rf"(?<!\w){re.escape(pattern)}(?!\w)",
                text,
                re.IGNORECASE,
            ) is not None
        if rule.match_type in {"phrase", "indicator"}:
            return pattern.casefold() in text.casefold()
        if rule.match_type == "regex":
            return re.search(pattern, text, re.IGNORECASE) is not None
        return False

    def evaluate(
        self, text: str, category: str | None = None
    ) -> list[dict[str, Any]]:
        if len(text) > MAX_TEXT_LENGTH:
            raise ValueError("Detection text exceeds the maximum length")

        results = []
        for rule in self.list_rules(include_disabled=False):
            if (
                category
                and rule.incident_categories
                and category not in rule.incident_categories
            ):
                continue

            if self._matches(rule, text):
                results.append({
                    "rule_id": rule.id,
                    "rule_name": rule.name,
                    "rule_version": rule.version,
                    "priority": rule.priority,
                    "severity": rule.severity,
                    "confidence": rule.confidence,
                    "incident_categories": rule.incident_categories,
                    "indicator_type": rule.indicator_type,
                })
        return results

    def get_history(self, rule_id: str) -> list[dict[str, Any]]:
        with self._lock:
            if rule_id not in self._rules:
                raise KeyError("Rule not found")
            return deepcopy(self._history[rule_id])

    def rollback(
        self, rule_id: str, version: int, actor: str
    ) -> DetectionRule:
        with self._lock:
            if rule_id not in self._rules:
                raise KeyError("Rule not found")

            history = self._history[rule_id]
            target = next(
                (
                    entry["snapshot"]
                    for entry in history
                    if entry["version"] == version
                ),
                None,
            )
            if target is None:
                raise KeyError("Rule version not found")

            current = self._rules[rule_id]
            restored = dict(target)
            restored["version"] = current.version + 1
            restored["updated_at"] = _now()
            restored["modified_by"] = actor

            rule = DetectionRule(**restored)
            self._validate(rule)
            self._rules[rule_id] = rule
            history.append({
                "version": rule.version,
                "action": f"rollback_to_{version}",
                "actor": actor,
                "timestamp": _now(),
                "snapshot": self._snapshot(rule),
            })
            return rule.model_copy(deep=True)


rule_engine = RuleEngine()
