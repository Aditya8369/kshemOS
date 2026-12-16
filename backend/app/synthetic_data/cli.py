from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from .generator import FixtureConfig, generate_dataset, load_dataset, write_dataset
from .privacy import validate_fixture_tree


def _development_only() -> None:
    environment = os.getenv("KSHEMOS_ENVIRONMENT", "").lower()
    if environment not in {"development", "dev", "test", "local"}:
        raise SystemExit("Synthetic fixtures are disabled outside development/test environments")
    if os.getenv("KSHEMOS_ALLOW_SYNTHETIC_DATA", "").lower() not in {"1", "true", "yes"}:
        raise SystemExit("Set KSHEMOS_ALLOW_SYNTHETIC_DATA=1 to explicitly enable fixture generation")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="kshemos-synthetic", description="Generate and validate development-only synthetic fixtures")
    sub = parser.add_subparsers(dest="command", required=True)
    generate = sub.add_parser("generate")
    generate.add_argument("--output", type=Path, required=True)
    generate.add_argument("--seed", type=int, default=448)
    generate.add_argument("--size", type=int, default=12)
    generate.add_argument("--language", choices=["en", "hi", "bn", "ta"], default="en")
    generate.add_argument("--region", choices=["Delhi", "Mumbai", "Kolkata", "Chennai", "Pune"], default="Delhi")
    generate.add_argument("--config", type=Path)
    validate = sub.add_parser("validate")
    validate.add_argument("path", type=Path)
    remove = sub.add_parser("remove")
    remove.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    _development_only()
    if args.command == "generate":
        config = json.loads(args.config.read_text()) if args.config else {"seed": args.seed, "size": args.size, "language": args.language, "region": args.region}
        bundle = generate_dataset(FixtureConfig.model_validate(config))
        write_dataset(bundle, args.output)
        print(f"Generated {sum(bundle['manifest']['record_counts'].values())} records at {args.output}")
    elif args.command == "validate":
        if args.path.is_dir():
            load_dataset(args.path / "dataset.json")
            validate_fixture_tree(args.path)
        else:
            load_dataset(args.path)
        print("Synthetic fixture validation passed")
    elif args.command == "remove":
        target = args.path.resolve()
        marker = target / ".kshemos-synthetic-fixtures"
        if not marker.is_file() or marker.read_text(encoding="utf-8") != "synthetic-fixtures-v1\\n":
            raise SystemExit("Refusing to remove directory without a valid synthetic-fixture marker")
        shutil.rmtree(target)
        print(f"Removed synthetic fixture directory: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
