from __future__ import annotations

from typing import Any

_TYPES: dict[str, type[object] | tuple[type[object], ...]] = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}


def validate_input(schema: dict[str, Any], value: dict[str, object]) -> list[str]:
    errors: list[str] = []
    for name in schema.get("required", []):
        if name not in value:
            errors.append(f"missing required property: {name}")
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return ["invalid tool schema properties"]
    for name, item in value.items():
        rule = properties.get(name)
        if not isinstance(rule, dict):
            continue
        expected_name = rule.get("type")
        if not isinstance(expected_name, str):
            continue
        expected = _TYPES.get(expected_name)
        if expected is not None and not isinstance(item, expected):
            errors.append(f"property {name} must be {expected_name}")
    return errors
