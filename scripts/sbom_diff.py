#!/usr/bin/env python3
"""Compare two SPDX SBOMs and report dependency changes."""

import argparse
import json
import re
import sys
from pathlib import Path


def package_inventory(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    inventory = {}

    for package in data.get("packages", []):
        name = package.get("name", "<unnamed>")
        version = package.get("versionInfo") or "unknown"

        purls = [
            ref["referenceLocator"]
            for ref in package.get("externalRefs", [])
            if ref.get("referenceType") == "purl"
            and ref.get("referenceLocator")
        ]

        identifier = re.sub(r"@[^/?#]+(?=[?#]|$)", "", purls[0]) if purls else name.lower()
        inventory[identifier] = {
            "name": name,
            "version": version,
        }

    return inventory


def compare_sboms(previous, current):
    old = package_inventory(previous)
    new = package_inventory(current)

    added = [new[key] for key in sorted(new.keys() - old.keys())]
    removed = [old[key] for key in sorted(old.keys() - new.keys())]

    changed = []
    unchanged = []

    for key in sorted(old.keys() & new.keys()):
        before = old[key]
        after = new[key]

        if before["version"] != after["version"]:
            changed.append({
                "name": after["name"],
                "previous_version": before["version"],
                "current_version": after["version"],
            })
        else:
            unchanged.append(after)

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged_count": len(unchanged),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--previous", required=True)
    parser.add_argument("--current", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()

    try:
        result = compare_sboms(args.previous, args.current)
    except (OSError, json.JSONDecodeError, TypeError, KeyError) as exc:
        print(f"SBOM comparison failed: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(result, indent=2)

    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")

    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
