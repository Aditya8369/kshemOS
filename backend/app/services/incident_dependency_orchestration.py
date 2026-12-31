"""Cross-department incident task dependency orchestration."""

from __future__ import annotations

import threading
from typing import Any


class IncidentDependencyOrchestrator:
    """Manage prerequisite-based tasks across incident departments."""

    def __init__(self) -> None:
        self._tasks: dict[str, dict[str, Any]] = {}
        self._dependencies: dict[str, list[dict[str, Any]]] = {}
        self._history: list[dict[str, Any]] = []
        self._lock = threading.RLock()

    def create_task(
        self,
        task_id: str,
        department: str,
        due_at: int,
        now: int = 0,
    ) -> dict[str, Any]:
        with self._lock:
            task_id = task_id.strip()
            department = department.strip()

            if not task_id or not department:
                raise ValueError("Task ID and department are required")
            if task_id in self._tasks:
                raise ValueError("Task already exists")

            task = {
                "task_id": task_id,
                "department": department,
                "status": "pending",
                "due_at": due_at,
                "created_at": now,
                "completed_at": None,
            }
            self._tasks[task_id] = task
            self._dependencies[task_id] = []
            self._record("task_created", task_id, now, department=department)
            return self.get_task(task_id, now)

    def _has_path(self, start: str, target: str) -> bool:
        pending = [start]
        visited: set[str] = set()

        while pending:
            current = pending.pop()
            if current == target:
                return True
            if current in visited:
                continue
            visited.add(current)
            pending.extend(
                item["prerequisite_id"]
                for item in self._dependencies.get(current, [])
            )
        return False

    def add_dependency(
        self,
        task_id: str,
        prerequisite_id: str,
        mandatory: bool = True,
        now: int = 0,
    ) -> dict[str, Any]:
        with self._lock:
            if task_id not in self._tasks or prerequisite_id not in self._tasks:
                raise ValueError("Task or prerequisite does not exist")
            if task_id == prerequisite_id or self._has_path(prerequisite_id, task_id):
                raise ValueError("Dependency would create a cycle")
            if any(
                item["prerequisite_id"] == prerequisite_id
                for item in self._dependencies[task_id]
            ):
                raise ValueError("Dependency already exists")

            dependency = {
                "prerequisite_id": prerequisite_id,
                "mandatory": mandatory,
                "created_at": now,
            }
            self._dependencies[task_id].append(dependency)
            self._record(
                "dependency_added",
                task_id,
                now,
                prerequisite_id=prerequisite_id,
                mandatory=mandatory,
            )
            return self.get_task(task_id, now)

    def _blocked_by(self, task_id: str) -> list[str]:
        return [
            item["prerequisite_id"]
            for item in self._dependencies[task_id]
            if item["mandatory"]
            and self._tasks[item["prerequisite_id"]]["status"] != "completed"
        ]

    def get_task(self, task_id: str, now: int = 0) -> dict[str, Any]:
        with self._lock:
            if task_id not in self._tasks:
                raise ValueError("Task does not exist")

            task = dict(self._tasks[task_id])
            blocked_by = self._blocked_by(task_id)
            task["blocked"] = bool(blocked_by)
            task["blocked_by"] = blocked_by
            task["overdue"] = (
                task["status"] != "completed" and now > task["due_at"]
            )
            if task["status"] != "completed":
                task["status"] = "blocked" if blocked_by else "pending"
            return task

    def update_task_status(
        self,
        task_id: str,
        status: str,
        now: int = 0,
    ) -> dict[str, Any]:
        with self._lock:
            if task_id not in self._tasks:
                raise ValueError("Task does not exist")
            if status not in {"pending", "completed"}:
                raise ValueError("Unsupported task status")

            if status == "completed":
                blocked_by = self._blocked_by(task_id)
                if blocked_by:
                    raise ValueError(
                        f"Task is blocked by incomplete prerequisites: {blocked_by}"
                    )

            task = self._tasks[task_id]
            previous_status = task["status"]
            task["status"] = status
            task["completed_at"] = now if status == "completed" else None
            self._record(
                "task_status_changed",
                task_id,
                now,
                previous_status=previous_status,
                status=status,
            )
            return self.get_task(task_id, now)

    def reassign_department(
        self,
        task_id: str,
        department: str,
        now: int = 0,
    ) -> dict[str, Any]:
        with self._lock:
            if task_id not in self._tasks:
                raise ValueError("Task does not exist")
            department = department.strip()
            if not department:
                raise ValueError("Department is required")

            task = self._tasks[task_id]
            previous_department = task["department"]
            if previous_department != department:
                task["department"] = department
                self._record(
                    "department_reassigned",
                    task_id,
                    now,
                    previous_department=previous_department,
                    department=department,
                )
            return self.get_task(task_id, now)

    def department_completion(self, now: int = 0) -> dict[str, dict[str, int]]:
        with self._lock:
            result: dict[str, dict[str, int]] = {}
            for task_id in self._tasks:
                task = self.get_task(task_id, now)
                department = task["department"]
                summary = result.setdefault(
                    department,
                    {"total": 0, "completed": 0, "blocked": 0, "overdue": 0},
                )
                summary["total"] += 1
                summary["completed"] += task["status"] == "completed"
                summary["blocked"] += task["blocked"]
                summary["overdue"] += task["overdue"]
            return result

    def orchestration_history(self, task_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            return [
                dict(entry)
                for entry in self._history
                if task_id is None or entry["task_id"] == task_id
            ]

    def _record(
        self,
        event: str,
        task_id: str,
        now: int,
        **details: Any,
    ) -> None:
        self._history.append({
            "event": event,
            "task_id": task_id,
            "timestamp": now,
            **details,
        })
