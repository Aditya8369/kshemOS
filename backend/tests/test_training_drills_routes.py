"""Regression test ensuring training_drills routes do not collide with drills."""
from app.routers import drills, training_drills


def _route_signatures(router):
    return {
        (method, route.path)
        for route in router.routes
        for method in (getattr(route, "methods", None) or ())
    }


def test_training_drills_uses_distinct_prefix_without_collisions():
    assert training_drills.router.prefix == "/api/training-drills"
    overlap = _route_signatures(drills.router) & _route_signatures(training_drills.router)
    assert overlap == set(), f"Unexpected route collision: {sorted(overlap)}"
