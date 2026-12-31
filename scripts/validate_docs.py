#!/usr/bin/env python3
"""Offline validation of local Markdown links and opted-in OpenAPI examples."""
from __future__ import annotations
import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

METHODS = frozenset(("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"))
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(<([^<>\n]+)>\)|(?<!!)\[[^\]\n]+\]\(([^()\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_LINK = re.compile(r"\b(?:href|src)\s*=\s*['\"]([^'\"]+)['\"]")
REF_LINK = re.compile(r"^\s*\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))", re.M)
FENCE = re.compile(r"^\s*(\x60{3,}|~{3,})(.*)$")
CONTRACT = re.compile(r"^\s*(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(/\S+)\s*$", re.I)
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
CODE_SPAN = re.compile(r"(?<!\x60)\x60[^\x60\n]+\x60(?!\x60)")

@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    message: str
    def __str__(self):
        return f"{self.path}:{self.line}: {self.message}"

def slugs(source: str) -> set[str]:
    found = set()
    seen = {}
    for line in source.splitlines():
        match = HEADING.match(line)
        if not match:
            continue
        label = CODE_SPAN.sub(lambda m: m.group()[1:-1], match.group(2))
        label = re.sub(r"<[^>]*>", "", label)
        label = re.sub(r"[^\w\- ]", "", label.lower().strip()).replace(" ", "-")
        if not label:
            continue
        count = seen.get(label, 0)
        seen[label] = count + 1
        found.add(label if count == 0 else f"{label}-{count}")
    return found

def markdown_files(root: Path) -> list[Path]:
    candidates = [root / "README.md", *root.glob("docs/**/*.md"), *root.glob("backend/docs/**/*.md")]
    return sorted({p for p in candidates if p.is_file()})

def strip_fences(text: str):
    opening = None
    for number, line in enumerate(text.splitlines(), 1):
        fence = FENCE.match(line)
        if fence:
            chars = fence.group(1)
            if opening is None:
                opening = chars
            elif chars[0] == opening[0] and len(chars) >= len(opening):
                opening = None
            continue
        if opening is None:
            yield number, line

def validate_link(root: Path, markdown: Path, number: int, raw: str) -> list[Finding]:
    value = raw.strip().replace("&amp;", "&")
    if not value or value.startswith(("//", "mailto:", "tel:", "data:")):
        return []
    try:
        parsed = urlsplit(value)
    except ValueError:
        return [Finding(markdown.relative_to(root), number, f"invalid link: {value}")]
    if parsed.scheme or parsed.netloc:
        return []  # No HTTP requests, even for invalid external URLs.
    raw_path, fragment = unquote(parsed.path), unquote(parsed.fragment)
    if raw_path.startswith("/"):
        return []  # Site-root URLs (such as /docs) are not repo files.
    if not raw_path and not fragment:
        return []
    target = (markdown.parent / raw_path).resolve() if raw_path else markdown.resolve()
    if not target.is_relative_to(root.resolve()):
        return [Finding(markdown.relative_to(root), number, f"link escapes repository: {value}")]
    if not target.exists():
        return [Finding(markdown.relative_to(root), number, f"broken repository link: {value}")]
    if fragment and target.suffix.lower() == ".md" and target.is_file():
        if fragment not in slugs(target.read_text(encoding="utf-8-sig")):
            return [Finding(markdown.relative_to(root), number, f"missing Markdown anchor: {value}")]
    return []

def check_links(root: Path, files: list[Path]) -> list[Finding]:
    failures = []
    for markdown in files:
        source = markdown.read_text(encoding="utf-8-sig")
        for number, line in strip_fences(source):
            links = [m.group(1) or m.group(2) for m in LINK.finditer(line)]
            links.extend(m.group(1) for m in HTML_LINK.finditer(line))
            ref = REF_LINK.match(line)
            if ref:
                links.append(ref.group(1) or ref.group(2))
            for value in links:
                failures.extend(validate_link(root, markdown, number, value))
    return failures

def resolve_schema(spec: dict, schema: dict) -> dict:
    seen = set()
    while "$ref" in schema:
        ref = schema["$ref"]
        if not isinstance(ref, str) or not ref.startswith("#/components/schemas/") or ref in seen:
            raise ValueError(f"unresolvable OpenAPI reference {ref!r}")
        seen.add(ref)
        key = ref.removeprefix("#/components/schemas/").replace("~1", "/").replace("~0", "~")
        schema = spec.get("components", {}).get("schemas", {}).get(key)
        if not isinstance(schema, dict):
            raise ValueError(f"missing referenced schema {ref}")
    return schema

def validate_value(spec: dict, schema: dict, value: object, at: str = "body") -> list[str]:
    schema = resolve_schema(spec, schema)
    if "allOf" in schema:
        return [err for part in schema["allOf"] for err in validate_value(spec, part, value, at)]
    if "oneOf" in schema or "anyOf" in schema:
        candidates = schema.get("oneOf", schema.get("anyOf", []))
        if any(not validate_value(spec, candidate, value, at) for candidate in candidates):
            return []
        return [f"{at}: no schema alternative matched"]
    typ = schema.get("type")
    if isinstance(typ, list):
        if value is None and "null" in typ:
            return []
        typ = next((t for t in typ if t != "null"), None)
    if value is None and schema.get("nullable"):
        return []
    if typ == "object" or (typ is None and "properties" in schema):
        if not isinstance(value, dict):
            return [f"{at}: expected object"]
        props = schema.get("properties", {})
        errors = [f"{at}.{key}: missing required field" for key in schema.get("required", []) if key not in value]
        for key, item in value.items():
            if key in props:
                errors.extend(validate_value(spec, props[key], item, f"{at}.{key}"))
            elif schema.get("additionalProperties", True) is False:
                errors.append(f"{at}.{key}: unknown field")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors.extend(validate_value(spec, schema["additionalProperties"], item, f"{at}.{key}"))
        return errors
    checks = {
        "array": lambda v: isinstance(v, list),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (float, int)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }
    if typ in checks and not checks[typ](value):
        return [f"{at}: expected {typ}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{at}: value {value!r} is not in allowed enum"]
    if typ == "array" and isinstance(value, list) and isinstance(schema.get("items"), dict):
        return [err for i, item in enumerate(value) for err in validate_value(spec, schema["items"], item, f"{at}[{i}]")]
    return []

def match_route(spec: dict, method: str, path: str):
    endpoint = urlsplit(path).path.rstrip("/") or "/"
    for template, operations in spec.get("paths", {}).items():
        if not isinstance(operations, dict):
            continue
        pattern = "^" + re.sub(r"\\\{[^{}]+\\\}", "[^/]+", re.escape(template.rstrip("/") or "/")) + "$"
        if re.match(pattern, endpoint):
            operation = operations.get(method.lower())
            if isinstance(operation, dict):
                return operation, None
            return None, f"HTTP method {method} not registered for {path}"
    return None, f"API route {method} {path} missing from OpenAPI"

def check_route_tables(root: Path, files: list[Path], spec: dict) -> list[Finding]:
    failures = []
    cell = re.compile(r"^\s*\|\s*\x60?(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\x60?\s*\|\s*\x60?(/[^\s|\x60]+)\x60?\s*\|", re.I)
    for markdown in files:
        enabled = False
        previous = 0
        for number, line in strip_fences(markdown.read_text(encoding="utf-8-sig")):
            if number != previous + 1:
                enabled = False  # A fenced example ends any active route table.
            previous = number
            if line.strip() == "<!-- api-routes:check -->":
                enabled = True
                continue
            if enabled and not line.strip():
                enabled = False
            if not enabled:
                continue
            match = cell.match(line)
            if match:
                _, error = match_route(spec, match.group(1).upper(), match.group(2))
                if error:
                    failures.append(Finding(markdown.relative_to(root), number, error))
    return failures

def parse_contracts(root: Path, files: list[Path], spec: dict) -> list[Finding]:
    failures = []
    for markdown in files:
        lines = markdown.read_text(encoding="utf-8-sig").splitlines()
        index = 0
        while index < len(lines):
            start = FENCE.match(lines[index])
            if not start:
                index += 1
                continue
            fence, info = start.group(1), start.group(2).strip().lower()
            start_line = index + 1
            index += 1
            body = []
            while index < len(lines):
                close = FENCE.match(lines[index])
                if close and close.group(1)[0] == fence[0] and len(close.group(1)) >= len(fence):
                    break
                body.append(lines[index])
                index += 1
            index += 1
            if not info.startswith("api-contract") or "skip" in info.split():
                continue
            nonempty = [(n, line) for n, line in enumerate(body, start_line + 1) if line.strip()]
            if not nonempty:
                failures.append(Finding(markdown.relative_to(root), start_line, "empty api-contract block"))
                continue
            number, request = nonempty[0]
            match = CONTRACT.match(request)
            if not match:
                failures.append(Finding(markdown.relative_to(root), number, "expected METHOD /api/path in api-contract block"))
                continue
            method, endpoint = match.group(1).upper(), match.group(2)
            operation, error = match_route(spec, method, endpoint)
            if error:
                failures.append(Finding(markdown.relative_to(root), number, error))
                continue
            payload = "\n".join(line for _, line in nonempty[1:])
            if not payload:
                continue
            try:
                parsed = json.loads(payload)
            except json.JSONDecodeError as exc:
                failures.append(Finding(markdown.relative_to(root), nonempty[1][0] + exc.lineno - 1, f"invalid JSON example: {exc.msg}"))
                continue
            content = operation.get("requestBody", {}).get("content", {})
            media = content.get("application/json")
            if not media:
                failures.append(Finding(markdown.relative_to(root), number, f"{method} {endpoint} has no JSON request body"))
                continue
            try:
                for err in validate_value(spec, media.get("schema", {}), parsed):
                    failures.append(Finding(markdown.relative_to(root), nonempty[1][0], err))
            except ValueError as exc:
                failures.append(Finding(markdown.relative_to(root), number, str(exc)))
    return failures

def load_openapi() -> dict:
    backend = Path(__file__).resolve().parents[1] / "backend"
    sys.path.insert(0, str(backend))
    from app.main import app
    return app.openapi()

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--openapi", type=Path, help="Local OpenAPI JSON for offline/testing use")
    parser.add_argument("--links-only", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    files = markdown_files(root)
    failures = check_links(root, files)
    if not args.links_only:
        try:
            spec = json.loads(args.openapi.read_text(encoding="utf-8")) if args.openapi else load_openapi()
            failures.extend(parse_contracts(root, files, spec))
            failures.extend(check_route_tables(root, files, spec))
        except (ValueError, ImportError, OSError) as exc:
            print(f"OpenAPI initialization failed: {exc}", file=sys.stderr)
            return 2
    for issue in sorted(failures, key=lambda e: (str(e.path), e.line)):
        print(issue)
    print(f"Documentation validation: {len(files)} files, {len(failures)} issue(s)")
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
