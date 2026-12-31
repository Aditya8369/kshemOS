import pytest

from app.services.incident_dependency_orchestration import (
    IncidentDependencyOrchestrator,
)


def test_complex_cross_department_dependency_chain():
    service = IncidentDependencyOrchestrator()

    service.create_task("T1", "Roads", due_at=100, now=1)
    service.create_task("T2", "Electricity", due_at=200, now=2)
    service.create_task("T3", "Water", due_at=300, now=3)

    service.add_dependency("T2", "T1", now=4)
    service.add_dependency("T3", "T2", now=5)

    with pytest.raises(ValueError, match="incomplete prerequisites"):
        service.update_task_status("T3", "completed", now=10)

    assert service.get_task("T2", now=10)["blocked"] is True
    assert service.get_task("T3", now=10)["blocked_by"] == ["T2"]

    service.update_task_status("T1", "completed", now=20)
    assert service.get_task("T2", now=20)["blocked"] is False

    service.update_task_status("T2", "completed", now=30)
    service.update_task_status("T3", "completed", now=40)

    assert service.get_task("T3", now=40)["status"] == "completed"


def test_dependency_cycle_is_rejected():
    service = IncidentDependencyOrchestrator()
    service.create_task("A", "Roads", due_at=100)
    service.create_task("B", "Water", due_at=100)
    service.create_task("C", "Electricity", due_at=100)

    service.add_dependency("B", "A")
    service.add_dependency("C", "B")

    with pytest.raises(ValueError, match="cycle"):
        service.add_dependency("A", "C")


def test_reassignment_preserves_history():
    service = IncidentDependencyOrchestrator()
    service.create_task("T1", "Roads", due_at=100, now=1)

    service.reassign_department("T1", "Public Safety", now=10)

    task = service.get_task("T1")
    assert task["department"] == "Public Safety"

    history = service.orchestration_history("T1")
    reassignment = next(
        item for item in history
        if item["event"] == "department_reassigned"
    )
    assert reassignment["previous_department"] == "Roads"
    assert reassignment["department"] == "Public Safety"


def test_blocked_and_overdue_dependencies_are_reported():
    service = IncidentDependencyOrchestrator()
    service.create_task("T1", "Roads", due_at=10)
    service.create_task("T2", "Water", due_at=20)
    service.add_dependency("T2", "T1")

    task = service.get_task("T2", now=25)
    assert task["blocked"] is True
    assert task["overdue"] is True

    summary = service.department_completion(now=25)
    assert summary["Water"]["blocked"] == 1
    assert summary["Water"]["overdue"] == 1
