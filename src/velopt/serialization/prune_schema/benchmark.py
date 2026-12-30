"""Requests that carry a generated schema: as it is, or pruned once."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

from velopt.bench import Suite, Variant
from velopt.serialization.prune_schema import baseline, optimized

REQUESTS = 20


def generated_schema(fields: int, unused: int) -> dict[str, Any]:
    """A schema as generators write them, with a definition for every part and some left over."""
    definitions: dict[str, Any] = {
        f"Part{number}": {
            "title": f"Part {number}",
            "type": "object",
            "properties": {
                "title": {
                    "title": "Title",
                    "type": "string",
                    "maxLength": 8,
                    "examples": ["short"],
                },
                "amount": {"title": "Amount", "type": "integer", "minimum": number % 5},
                "next": {"$ref": f"#/$defs/Part{number + 1}"} if number % 3 else {"type": "null"},
            },
            "required": ["title", "amount"],
        }
        for number in range(fields + unused)
    }
    definitions[f"Part{fields + unused}"] = {"title": "Last", "type": "null"}
    return {
        "title": "Request",
        "$comment": "written by a generator",
        "type": "object",
        "properties": {
            f"field{n}": {"$ref": f"#/$defs/Part{n}", "title": f"Field {n}"} for n in range(fields)
        },
        "required": ["field0"],
        "additionalProperties": False,
        "$defs": definitions,
        "examples": [{"field0": {"title": "a", "amount": 3}}],
    }


def accepts(schema: Any, value: Any, root: Mapping[str, Any]) -> bool:
    """A small validator for the keywords that ``generated_schema`` uses."""
    if "$ref" in schema:
        return accepts(root["$defs"][schema["$ref"].rpartition("/")[2]], value, root)
    kinds = {"object": dict, "string": str, "integer": int, "null": type(None)}
    if not isinstance(value, kinds[schema["type"]]):
        return False
    if isinstance(value, dict):
        members = schema.get("properties", {})
        return (
            all(name in value for name in schema.get("required", ()))
            and (schema.get("additionalProperties", True) or value.keys() <= members.keys())
            and all(accepts(members[n], v, root) for n, v in value.items() if n in members)
        )
    if isinstance(value, str):
        return len(value) <= schema.get("maxLength", len(value))
    return value is None or bool(value >= schema.get("minimum", value))


def _samples(schema: Mapping[str, Any]) -> list[Any]:
    part = {"title": "a", "amount": 9}
    fields = list(schema["properties"])
    return [
        {"field0": part},
        {},
        {"field0": part, "other": 1},
        *({"field0": part, name: part} for name in fields),
        *({"field0": part, name: {**part, "amount": 1}} for name in fields),
        *({"field0": part, name: {**part, "title": "far too long"}} for name in fields),
        *({"field0": part, name: {**part, "next": part}} for name in fields),
        *({"field0": part, name: {**part, "next": None}} for name in fields),
    ]


def _same_verdicts(expected: list[str], result: list[str]) -> bool:
    before, after = (json.loads(requests[0])["schema"] for requests in (expected, result))
    verdicts = [
        [accepts(schema, sample, schema) for sample in _samples(before)]
        for schema in (before, after)
    ]
    return (
        len(expected) == len(result) and verdicts[0] == verdicts[1] and len(set(verdicts[0])) == 2
    )


def _send(prune: Callable[[Mapping[str, Any]], Any]) -> Callable[[dict[str, Any]], list[str]]:
    def run(schema: dict[str, Any]) -> list[str]:
        registered = prune(schema)
        return [json.dumps({"id": n, "schema": registered}) for n in range(REQUESTS)]

    return run


SUITE = Suite(
    technique="serialization.prune_schema",
    variants=(
        Variant("as generated", _send(baseline.prune_schema)),
        Variant("pruned once", _send(optimized.prune_schema)),
    ),
    datasets={
        "small": lambda: generated_schema(10, 10),
        "medium": lambda: generated_schema(60, 60),
        "large": lambda: generated_schema(400, 400),
    },
    equivalent=_same_verdicts,
    observe=lambda requests: {"bytes_per_request": len(requests[0])},
    time_is_secondary=True,
    notes=f"one registration and {REQUESTS} requests; both schemas judge the same samples alike",
)
