"""Sandboxed AST evaluator and dry-run diffing for custom detection rules.

Uses a strict `ast.parse(..., mode="eval")` allowlist. Never invokes `eval()` or `exec()`.
"""

from __future__ import annotations

import ast
import re
from typing import Any

MAX_EXPR_LENGTH = 500
MAX_AST_NODES = 40
MAX_AST_DEPTH = 10
MAX_REGEX_LENGTH = 120
MAX_SAMPLE_TEXT_LENGTH = 20000

ALLOWED_FUNCTIONS = {"contains", "regex_match"}

# Rejects classic catastrophic backtracking constructs (nested quantifiers).
REDOS_NESTED_QUANTIFIER_RE = re.compile(
    r"\((?:[^()]*[+*][^()]*)\)\s*[+*]|\((?:[^()]*\{[0-9,]+\}[^()]*)\)\s*[+*]"
)


class UnsafeRuleError(ValueError):
    """Raised when a custom rule expression violates sandbox or ReDoS policies."""


def _validate_regex(pattern: str) -> re.Pattern[str]:
    if not pattern or len(pattern) > MAX_REGEX_LENGTH:
        raise UnsafeRuleError(f"Regex length must be between 1 and {MAX_REGEX_LENGTH}.")
    if REDOS_NESTED_QUANTIFIER_RE.search(pattern):
        raise UnsafeRuleError("Unsafe regex rejected: potential ReDoS nested quantifier detected.")
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise UnsafeRuleError(f"Invalid regex pattern: {exc}") from exc


def _validate_ast(tree: ast.AST) -> dict[int, re.Pattern[str]]:
    node_count = 0
    compiled_regexes: dict[int, re.Pattern[str]] = {}

    def walk(node: ast.AST, depth: int) -> None:
        nonlocal node_count
        node_count += 1
        if node_count > MAX_AST_NODES:
            raise UnsafeRuleError(f"Expression exceeds maximum AST node count ({MAX_AST_NODES}).")
        if depth > MAX_AST_DEPTH:
            raise UnsafeRuleError(f"Expression exceeds maximum nesting depth ({MAX_AST_DEPTH}).")

        if isinstance(node, ast.Expression):
            walk(node.body, depth + 1)
        elif isinstance(node, ast.BoolOp):
            if not isinstance(node.op, (ast.And, ast.Or)):
                raise UnsafeRuleError("Unsupported boolean operator.")
            for val in node.values:
                walk(val, depth + 1)
        elif isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, ast.Not):
                raise UnsafeRuleError("Only logical 'not' unary operator is allowed.")
            walk(node.operand, depth + 1)
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCTIONS:
                raise UnsafeRuleError(
                    f"Disallowed function call. Allowed functions: {sorted(ALLOWED_FUNCTIONS)}."
                )
            if node.keywords or len(node.args) != 1:
                raise UnsafeRuleError(f"Function '{node.func.id}' requires exactly 1 positional string argument.")
            arg = node.args[0]
            if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str):
                raise UnsafeRuleError(f"Function '{node.func.id}' argument must be a string literal.")
            if node.func.id == "regex_match":
                compiled_regexes[id(node)] = _validate_regex(arg.value)
        else:
            raise UnsafeRuleError(f"Disallowed AST node: {type(node).__name__}.")

    walk(tree, 0)
    return compiled_regexes


def compile_sandboxed_rule(expression: str) -> tuple[ast.Expression, dict[int, re.Pattern[str]]]:
    """Parse and strictly validate a custom detection rule expression."""
    if not isinstance(expression, str) or not expression.strip():
        raise UnsafeRuleError("Rule expression must be a non-empty string.")
    expr = expression.strip()
    if len(expr) > MAX_EXPR_LENGTH:
        raise UnsafeRuleError(f"Rule expression exceeds maximum length ({MAX_EXPR_LENGTH}).")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise UnsafeRuleError(f"Invalid rule syntax: {exc.msg}") from exc
    compiled = _validate_ast(tree)
    return tree, compiled


def _eval_node(node: ast.AST, text: str, lowered: str, compiled: dict[int, re.Pattern[str]]) -> bool:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, text, lowered, compiled)
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(_eval_node(v, text, lowered, compiled) for v in node.values)
        return any(_eval_node(v, text, lowered, compiled) for v in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _eval_node(node.operand, text, lowered, compiled)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        arg = node.args[0]
        assert isinstance(arg, ast.Constant) and isinstance(arg.value, str)
        if node.func.id == "contains":
            return arg.value.lower() in lowered
        if node.func.id == "regex_match":
            return bool(compiled[id(node)].search(text))
    raise UnsafeRuleError(f"Unsupported runtime AST node: {type(node).__name__}.")


def evaluate_sandboxed_rule(expression: str, sample_text: str) -> bool:
    """Safely evaluate a validated AST rule expression against bounded sample text."""
    tree, compiled = compile_sandboxed_rule(expression)
    bounded = (sample_text or "")[:MAX_SAMPLE_TEXT_LENGTH]
    return _eval_node(tree, bounded, bounded.lower(), compiled)


def diff_rule_expressions(
    active_expression: str,
    candidate_expression: str,
    corpus: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare active vs candidate rule expressions across a sample incident corpus."""
    active_tree, active_rx = compile_sandboxed_rule(active_expression)
    cand_tree, cand_rx = compile_sandboxed_rule(candidate_expression)

    newly_matched: list[str] = []
    newly_missed: list[str] = []
    unchanged_matched: list[str] = []
    unchanged_unmatched: list[str] = []

    for item in corpus or []:
        if not isinstance(item, dict):
            continue
        inc_id = str(item.get("incident_id") or "").strip()
        if not inc_id:
            continue
        text = str(item.get("text") or "")[:MAX_SAMPLE_TEXT_LENGTH]
        lowered = text.lower()
        active_hit = _eval_node(active_tree, text, lowered, active_rx)
        cand_hit = _eval_node(cand_tree, text, lowered, cand_rx)

        if not active_hit and cand_hit:
            newly_matched.append(inc_id)
        elif active_hit and not cand_hit:
            newly_missed.append(inc_id)
        elif active_hit and cand_hit:
            unchanged_matched.append(inc_id)
        else:
            unchanged_unmatched.append(inc_id)

    newly_matched.sort()
    newly_missed.sort()
    unchanged_matched.sort()
    unchanged_unmatched.sort()

    return {
        "corpus_size": len(newly_matched) + len(newly_missed) + len(unchanged_matched) + len(unchanged_unmatched),
        "newly_matched": newly_matched,
        "newly_missed": newly_missed,
        "unchanged_matched": unchanged_matched,
        "unchanged_unmatched": unchanged_unmatched,
        "delta_summary": {
            "newly_matched_count": len(newly_matched),
            "newly_missed_count": len(newly_missed),
            "unchanged_matched_count": len(unchanged_matched),
            "unchanged_unmatched_count": len(unchanged_unmatched),
        },
        "production_modified": False,
    }
