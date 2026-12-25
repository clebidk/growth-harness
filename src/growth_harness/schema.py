"""JSON Schema loading and validation."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from growth_harness.paths import schemas_dir

SCHEMA_FILES = {
    "brand": "brand.schema.json",
    "prompt_set": "prompt_set.schema.json",
    "run": "run.schema.json",
    "answer": "answer.schema.json",
    "score": "score.schema.json",
    "fact": "fact.schema.json",
    "fix": "fix.schema.json",
    "approval": "approval.schema.json",
    "shipped_log": "shipped_log.schema.json",
    "business_config": "business_config.schema.json",
}


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_schema(name: str) -> dict[str, Any]:
    if name not in SCHEMA_FILES:
        raise KeyError(f"Unknown schema: {name}")
    return load_json(schemas_dir() / SCHEMA_FILES[name])


def validator_for(name: str) -> Draft202012Validator:
    if name not in SCHEMA_FILES:
        raise KeyError(f"Unknown schema: {name}")
    return _build_validator(schemas_dir() / SCHEMA_FILES[name])


@lru_cache(maxsize=None)
def _build_validator(path: Path) -> Draft202012Validator:
    # check_schema is far slower than validation itself, so do it once per file.
    schema = load_json(path)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate_instance(name: str, instance: Any) -> list[str]:
    validator = validator_for(name)
    errors = sorted(validator.iter_errors(instance), key=lambda err: list(err.path))
    return [_format_error(err) for err in errors]


def validate_or_raise(name: str, instance: Any) -> None:
    errors = validate_instance(name, instance)
    if errors:
        joined = "\n".join(errors)
        raise ValueError(f"{name} failed schema validation:\n{joined}")


def _format_error(err: ValidationError) -> str:
    path = ".".join(str(part) for part in err.path) or "<root>"
    return f"{path}: {err.message}"


def check_all_schemas() -> list[str]:
    problems: list[str] = []
    for name in SCHEMA_FILES:
        try:
            validator_for(name)
        except Exception as exc:  # noqa: BLE001 - schema check reports any load error
            problems.append(f"{name}: {exc}")
    return problems
