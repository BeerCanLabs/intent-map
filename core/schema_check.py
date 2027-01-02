"""Check a map against the skill's own JSON Schema files, including length limits.

Stdlib only, so validation works without the optional `jsonschema` package.
Only the keywords used by the files in `schemas/` are implemented.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schemas"
_CACHE: dict[str, dict] = {}

SCHEMA_FOR_TEMPLATE = {
    "epic-map-v3": "epic-map-v3",
    "epic-map-v4": "epic-map-v4",
    "initiative-map-v1": "initiative-map-v1",
}


def _load(name: str) -> dict:
    if name not in _CACHE:
        _CACHE[name] = json.loads((_SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    return _CACHE[name]


def _is_type(value: object, kind: str) -> bool:
    if kind == "object":
        return isinstance(value, dict)
    if kind == "array":
        return isinstance(value, list)
    if kind == "string":
        return isinstance(value, str)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    raise ValueError(f"unsupported schema type {kind!r}")


def _resolve(node: dict, root: dict) -> dict:
    while "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            raise ValueError(f"unsupported $ref {ref!r}")
        target: object = root
        for part in ref[2:].split("/"):
            target = target[part]  # type: ignore[index]
        node = target  # type: ignore[assignment]
    return node


def _matches(value: object, node: dict, root: dict) -> bool:
    return not _errors(value, node, root, "")


def _pattern_ok(pattern: str, value: str) -> bool:
    # JSON Schema patterns follow ECMA-262, where "$" is the end of the string;
    # in Python "$" also matches just before a trailing newline.
    if pattern.endswith("$") and not pattern.endswith("\\$"):
        return re.search(pattern[:-1] + r"\Z", value) is not None
    return re.search(pattern, value) is not None


def _errors(value: object, node: dict, root: dict, path: str) -> list[str]:
    node = _resolve(node, root)
    where = path or "map"
    if "type" in node and not _is_type(value, node["type"]):
        return [f"{where} must be of type {node['type']}"]
    out: list[str] = []
    if "const" in node and (value != node["const"] or isinstance(value, bool) != isinstance(node["const"], bool)):
        out.append(f"{where} must be {json.dumps(node['const'])}")
    if "enum" in node and not any(value == e and isinstance(value, bool) == isinstance(e, bool) for e in node["enum"]):
        out.append(f"{where} must be one of {', '.join(json.dumps(e) for e in node['enum'])}")
    for sub in node.get("allOf", []):
        out.extend(_errors(value, sub, root, path))
    if "anyOf" in node and not any(_matches(value, sub, root) for sub in node["anyOf"]):
        out.append(f"{where} does not match any allowed form")
    if "oneOf" in node and sum(_matches(value, sub, root) for sub in node["oneOf"]) != 1:
        out.append(f"{where} must match exactly one allowed form")
    if "not" in node and _matches(value, node["not"], root):
        out.append(f"{where} matches a form that is not allowed")
    if "if" in node:
        branch = "then" if _matches(value, node["if"], root) else "else"
        if branch in node:
            out.extend(_errors(value, node[branch], root, path))

    if isinstance(value, str):
        if "minLength" in node and len(value) < node["minLength"]:
            out.append(f"{where} must be at least {node['minLength']} characters, got {len(value)}")
        if "maxLength" in node and len(value) > node["maxLength"]:
            out.append(f"{where} must be at most {node['maxLength']} characters, got {len(value)}")
        if "pattern" in node and not _pattern_ok(node["pattern"], value):
            out.append(f"{where} must match {node['pattern']}")
    elif isinstance(value, dict):
        for key in node.get("required", []):
            if key not in value:
                out.append(f"{where} is missing required field {key}")
        for key, needed in node.get("dependentRequired", {}).items():
            if key in value:
                for dep in needed:
                    if dep not in value:
                        out.append(f"{where} needs {dep} when {key} is present")
        if "minProperties" in node and len(value) < node["minProperties"]:
            out.append(f"{where} must have at least {node['minProperties']} field(s)")
        props = node.get("properties", {})
        for key, item in value.items():
            child = f"{path}.{key}" if path else str(key)
            if key in props:
                out.extend(_errors(item, props[key], root, child))
            elif node.get("additionalProperties") is False:
                out.append(f"{where} has unknown field {key}")
    elif isinstance(value, list):
        if "minItems" in node and len(value) < node["minItems"]:
            out.append(f"{where} must have at least {node['minItems']} item(s), got {len(value)}")
        if "maxItems" in node and len(value) > node["maxItems"]:
            out.append(f"{where} must have at most {node['maxItems']} item(s), got {len(value)}")
        if "items" in node:
            for i, item in enumerate(value):
                out.extend(_errors(item, node["items"], root, f"{path}[{i}]"))
    elif isinstance(value, int) and not isinstance(value, bool):
        if "minimum" in node and value < node["minimum"]:
            out.append(f"{where} must be {node['minimum']} or more, got {value}")
    return out


def schema_errors(data: object, template: object) -> list[str]:
    """Schema problems for a map written as `template`; empty for templates without a schema file."""
    name = SCHEMA_FOR_TEMPLATE.get(template) if isinstance(template, str) else None
    if name is None:
        return []
    errors = _errors(data, _load(name), _load(name), "")
    seen: set[str] = set()
    unique = []
    for err in errors:
        if err not in seen:
            seen.add(err)
            unique.append(err)
    return unique
