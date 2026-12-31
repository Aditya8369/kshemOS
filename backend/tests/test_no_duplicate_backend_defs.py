"""Regression test for #1021: ensure no duplicate top-level definitions in fixed modules."""
import ast
from collections import Counter
from pathlib import Path
import py_compile

BACKEND_APP = Path(__file__).resolve().parents[1] / "app"
FIXED_MODULES = (
    "routers/cooloff_guard.py",
    "routers/doc_verifier.py",
    "routers/officer.py",
    "services/evidence.py",
    "services/fraud_graph.py",
    "services/officer_copilot.py",
)


def test_fixed_backend_modules_have_unique_top_level_definitions():
    for rel in FIXED_MODULES:
        path = BACKEND_APP / rel
        py_compile.compile(str(path), doraise=True)
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        counts = Counter(
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        )
        duplicates = {name: count for name, count in counts.items() if count > 1}
        assert duplicates == {}, f"{rel} has duplicate top-level definitions: {duplicates}"
