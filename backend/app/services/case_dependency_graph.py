"""Thread-safe dependency graph for investigation cases."""

from __future__ import annotations

import threading
from collections import deque


class DependencyGraphError(ValueError):
    """Raised for invalid or circular case dependencies."""


class CaseDependencyGraph:
    """Manage investigation case dependencies and readiness."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._dependencies: dict[str, set[str]] = {}
        self._completed: set[str] = set()
        self._revision = 0

    def _require_case(self, case_id: str) -> None:
        if not isinstance(case_id, str) or not case_id.strip():
            raise DependencyGraphError("A valid case ID is required")

    def _has_path(self, start: str, target: str) -> bool:
        pending = [start]
        visited = set()

        while pending:
            current = pending.pop()
            if current == target:
                return True
            if current in visited:
                continue

            visited.add(current)
            pending.extend(self._dependencies.get(current, set()))

        return False

    def add_dependency(self, case_id: str, depends_on: str) -> int:
        self._require_case(case_id)
        self._require_case(depends_on)

        with self._lock:
            if case_id == depends_on or self._has_path(depends_on, case_id):
                raise DependencyGraphError("Dependency would create a cycle")

            dependencies = self._dependencies.setdefault(case_id, set())
            self._dependencies.setdefault(depends_on, set())

            if depends_on not in dependencies:
                dependencies.add(depends_on)
                self._revision += 1

            return self._revision

    def remove_dependency(self, case_id: str, depends_on: str) -> int:
        with self._lock:
            dependencies = self._dependencies.get(case_id, set())

            if depends_on in dependencies:
                dependencies.remove(depends_on)
                self._revision += 1

            return self._revision

    def set_completed(self, case_id: str, completed: bool = True) -> int:
        self._require_case(case_id)

        with self._lock:
            self._dependencies.setdefault(case_id, set())

            if completed:
                self._completed.add(case_id)
            else:
                self._completed.discard(case_id)

            self._revision += 1
            return self._revision

    def blocker_paths(self, case_id: str) -> list[list[str]]:
        self._require_case(case_id)

        with self._lock:
            blockers = []
            pending = deque([(case_id, [case_id])])

            while pending:
                current, path = pending.popleft()

                for dependency in sorted(
                    self._dependencies.get(current, set())
                ):
                    next_path = path + [dependency]

                    if dependency not in self._completed:
                        blockers.append(next_path)

                    pending.append((dependency, next_path))

            return blockers

    def evaluate_readiness(self, case_id: str) -> dict:
        with self._lock:
            blockers = self.blocker_paths(case_id)

            return {
                "case_id": case_id,
                "ready": not blockers,
                "blocker_paths": blockers,
                "revision": self._revision,
            }

    def get_dependencies(self, case_id: str) -> list[str]:
        with self._lock:
            return sorted(self._dependencies.get(case_id, set()))


case_dependency_graph = CaseDependencyGraph()
