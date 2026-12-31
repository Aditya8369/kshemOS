"""Dependency manifest parsing for vulnerability impact tracking."""

import json
import re
from pathlib import Path


def parse_requirements(path: str | Path) -> list[dict]:
    """Parse Python requirements into normalized dependency records."""
    dependencies = []

    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if not line or line.startswith("#") or line.startswith(("-", "--")):
            continue

        line = line.split(" #", 1)[0].strip()
        match = re.match(
            r"^([A-Za-z0-9_.-]+)(?:\[([^\]]+)\])?\s*([<>=!~].*)?$",
            line,
        )

        if not match:
            continue

        dependencies.append({
            "name": match.group(1).lower().replace("_", "-"),
            "version_specifier": (match.group(3) or "").strip(),
            "extras": match.group(2).split(",") if match.group(2) else [],
            "source": str(path),
            "dependency_type": "direct",
        })

    return dependencies


def parse_package_json(path: str | Path) -> dict:
    """Read declared npm dependencies from package.json."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    dependencies = []

    for section in ("dependencies", "devDependencies", "optionalDependencies"):
        for name, version in data.get(section, {}).items():
            dependencies.append({
                "name": name,
                "version_specifier": version,
                "source": str(path),
                "dependency_type": "direct",
                "section": section,
            })

    return {
        "package": data.get("name", ""),
        "dependencies": dependencies,
    }


def parse_package_lock(path: str | Path) -> list[dict]:
    """Parse npm lockfile v2/v3 and classify direct/transitive packages."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    root = data.get("packages", {}).get("", {})

    direct_names = set()
    for section in ("dependencies", "devDependencies", "optionalDependencies"):
        direct_names.update(root.get(section, {}).keys())

    dependencies = []

    for location, details in data.get("packages", {}).items():
        if not location or not location.startswith("node_modules/"):
            continue

        name = location.rsplit("node_modules/", 1)[-1]

        dependencies.append({
            "name": name,
            "version": details.get("version"),
            "source": str(path),
            "dependency_type": (
                "direct" if name in direct_names and
                location.count("node_modules/") == 1
                else "transitive"
            ),
        })

    return dependencies
