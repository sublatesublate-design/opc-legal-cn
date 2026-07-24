#!/usr/bin/env python3
"""Validate seed and task catalog against the bundled JSON Schemas."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ModuleNotFoundError as error:
    raise SystemExit(
        "Missing dependency: install jsonschema>=4.18,<5 from requirements.txt"
    ) from error


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_ROOT = ROOT / "data" / "schema"
SEED = ROOT / "data" / "seed.json"
TASK_CATALOG = ROOT / "data" / "task_catalog.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def readable_path(error) -> str:
    return "/".join(str(part) for part in error.absolute_path) or "<root>"


def validate(instance: dict, schema: dict, label: str) -> list[str]:
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [
        f"{label}/{readable_path(error)}: {error.message}"
        for error in sorted(
            validator.iter_errors(instance),
            key=lambda item: (list(item.absolute_path), item.message),
        )
    ]


def main() -> int:
    seed_schema = load(SCHEMA_ROOT / "seed.schema.json")
    event_schema = load(SCHEMA_ROOT / "event-rule.schema.json")
    task_schema = load(SCHEMA_ROOT / "task-catalog.schema.json")

    for name, schema in (
        ("seed.schema.json", seed_schema),
        ("event-rule.schema.json", event_schema),
        ("task-catalog.schema.json", task_schema),
    ):
        try:
            Draft202012Validator.check_schema(schema)
        except Exception as error:
            print(f"Invalid JSON Schema {name}: {error}")
            return 1

    resolved_seed_schema = deepcopy(seed_schema)
    resolved_seed_schema["properties"]["event_rules"]["items"] = event_schema

    seed = load(SEED)
    catalog = load(TASK_CATALOG)
    errors = validate(seed, resolved_seed_schema, "seed.json")
    errors.extend(validate(catalog, task_schema, "task_catalog.json"))

    if errors:
        print("Schema validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(
        f"Schema validation passed: seed.json, {len(seed['event_rules'])} "
        "event rules, task_catalog.json, and 3 Draft 2020-12 schemas."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
