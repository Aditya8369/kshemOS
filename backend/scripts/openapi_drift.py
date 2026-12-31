import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app


BASELINE = Path(__file__).resolve().parents[1] / "openapi" / "openapi.json"


def load_schema(path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def operations(schema):
    result = {}
    for path, path_item in schema.get("paths", {}).items():
        for method, operation in path_item.items():
            if method.lower() in {
                "get", "post", "put", "patch", "delete", "options", "head"
            }:
                result[(path, method.upper())] = operation
    return result


def resolve_ref(schema, root):
    while isinstance(schema, dict) and "$ref" in schema:
        ref = schema["$ref"]
        if not ref.startswith("#/"):
            return schema
        value = root
        for part in ref[2:].split("/"):
            value = value.get(part, {})
        schema = value
    return schema


def compare_schema(old, new, root, location, direction, changes):
    old = resolve_ref(old or {}, root)
    new = resolve_ref(new or {}, root)

    if not isinstance(old, dict) or not isinstance(new, dict):
        return

    old_type = old.get("type")
    new_type = new.get("type")

    if old_type and new_type and old_type != new_type:
        changes.append(f"{location}: type changed from {old_type} to {new_type}")
        return

    old_enum = old.get("enum")
    new_enum = new.get("enum")
    if old_enum is not None and new_enum is not None:
        if not set(new_enum).issuperset(old_enum):
            changes.append(f"{location}: enum values were removed")

    old_required = set(old.get("required", []))
    new_required = set(new.get("required", []))

    if direction == "request":
        for name in sorted(new_required - old_required):
            changes.append(f"{location}.{name}: newly required request property")

    old_properties = old.get("properties", {})
    new_properties = new.get("properties", {})

    for name in sorted(set(old_properties) - set(new_properties)):
        if direction == "response":
            changes.append(f"{location}.{name}: response property removed")
        else:
            changes.append(f"{location}.{name}: request property removed")

    for name in sorted(set(old_properties) & set(new_properties)):
        compare_schema(
            old_properties[name],
            new_properties[name],
            root,
            f"{location}.{name}",
            direction,
            changes,
        )

    old_items = old.get("items")
    new_items = new.get("items")
    if old_items and new_items:
        compare_schema(
            old_items, new_items, root, f"{location}[]", direction, changes
        )


def media_schemas(container):
    result = []
    for media_type, media in container.get("content", {}).items():
        if "schema" in media:
            result.append((media_type, media["schema"]))
    return result


def compare_operation(old, new, root, label, changes):
    old_parameters = {
        (p.get("in"), p.get("name")): p
        for p in old.get("parameters", [])
    }
    new_parameters = {
        (p.get("in"), p.get("name")): p
        for p in new.get("parameters", [])
    }

    for key in sorted(set(old_parameters) - set(new_parameters)):
        changes.append(f"{label}: parameter removed: {key[0]} {key[1]}")

    for key in sorted(set(old_parameters) & set(new_parameters)):
        before = old_parameters[key]
        after = new_parameters[key]
        if not before.get("required") and after.get("required"):
            changes.append(f"{label}: parameter became required: {key[1]}")
        if "schema" in before and "schema" in after:
            compare_schema(
                before["schema"], after["schema"], root,
                f"{label} parameter {key[1]}", "request", changes
            )

    old_body = old.get("requestBody", {})
    new_body = new.get("requestBody", {})

    if old_body and new_body:
        if not old_body.get("required") and new_body.get("required"):
            changes.append(f"{label}: request body became required")

        old_media = dict(media_schemas(old_body))
        new_media = dict(media_schemas(new_body))

        for media_type in sorted(set(old_media) & set(new_media)):
            compare_schema(
                old_media[media_type], new_media[media_type], root,
                f"{label} request {media_type}", "request", changes
            )

    old_responses = old.get("responses", {})
    new_responses = new.get("responses", {})

    for status in sorted(set(old_responses) - set(new_responses)):
        changes.append(f"{label}: response status removed: {status}")

    for status in sorted(set(old_responses) & set(new_responses)):
        old_media = dict(media_schemas(old_responses[status]))
        new_media = dict(media_schemas(new_responses[status]))

        for media_type in sorted(set(old_media) & set(new_media)):
            compare_schema(
                old_media[media_type], new_media[media_type], root,
                f"{label} response {status} {media_type}", "response", changes
            )


def compare(baseline, current):
    old_ops = operations(baseline)
    new_ops = operations(current)

    removed = sorted(set(old_ops) - set(new_ops))
    added = sorted(set(new_ops) - set(old_ops))
    breaking = []

    for key in sorted(set(old_ops) & set(new_ops)):
        label = f"{key[1]} {key[0]}"
        compare_operation(
            old_ops[key], new_ops[key], current, label, breaking
        )

    return removed, added, sorted(set(breaking))


def main():
    parser = argparse.ArgumentParser(
        description="Compare the current FastAPI OpenAPI schema with its baseline."
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Replace the approved OpenAPI baseline with the current schema.",
    )
    args = parser.parse_args()

    current = app.openapi()

    if args.update:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        BASELINE.write_text(
            json.dumps(current, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"Updated OpenAPI baseline: {BASELINE}")
        return 0

    if not BASELINE.exists():
        print(f"ERROR: OpenAPI baseline not found: {BASELINE}")
        print("Generate it with: python scripts/openapi_drift.py --update")
        return 2

    baseline = load_schema(BASELINE)
    removed, added, breaking = compare(baseline, current)

    print("OpenAPI schema drift report")
    print("===========================")

    print(f"\nRemoved endpoints: {len(removed)}")
    for method, path in removed:
        print(f"  - {method} {path}")

    print(f"\nNew endpoints: {len(added)}")
    for method, path in added:
        print(f"  + {method} {path}")

    print(f"\nBreaking changes: {len(breaking)}")
    for change in breaking:
        print(f"  ! {change}")

    if breaking or removed:
        print("\nFAILED: Breaking API schema drift detected.")
        return 1

    print("\nPASSED: No breaking API schema drift detected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

