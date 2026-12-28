"""Requests that carry their schema with them, a few different ones, one of them invalid.

``compile_schema`` is a small compiler for a part of JSON Schema, made for this comparison.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.caching.compiled_cache import CompiledCache
from velopt.caching.compiled_cache.baseline import CompiledEachTime

Check = Callable[[Any], list[str]]

_TESTS = {
    "object": "isinstance({0}, dict)",
    "array": "isinstance({0}, list)",
    "string": "isinstance({0}, str)",
    "boolean": "isinstance({0}, bool)",
    "integer": "isinstance({0}, int) and not isinstance({0}, bool)",
    "number": "isinstance({0}, (int, float)) and not isinstance({0}, bool)",
}


class _Writer:
    """Writes the Python source of a check, part by part."""

    def __init__(self, closed: bool) -> None:
        self.closed = closed
        self.lines = ["def check(v0):", "    problems = []"]
        self.constants: dict[str, Any] = {}

    def constant(self, value: Any) -> str:
        name = f"c{len(self.constants)}"
        self.constants[name] = value
        return name

    def line(self, depth: int, text: str) -> None:
        self.lines.append("    " * depth + text)

    def part(self, schema: dict[str, Any], value: str, at: str, depth: int) -> None:
        kind = schema.get("type", "object")
        if kind not in _TESTS:
            raise ValueError(f"{at}: unknown type {kind!r}")

        def problem(depth: int, condition: str, text: str) -> None:
            self.line(depth, f"if {condition}:")
            self.line(depth + 1, f"problems.append({self.constant(f'{at}: {text}')})")

        problem(depth, f"not ({_TESTS[kind].format(value)})", f"not of type {kind}")
        self.line(depth, "else:")
        inside = depth + 1
        self.line(inside, "pass")
        if "enum" in schema:
            allowed = self.constant(schema["enum"])
            problem(inside, f"{value} not in {allowed}", f"not one of {schema['enum']}")
        if "minimum" in schema:
            least = self.constant(schema["minimum"])
            problem(inside, f"{value} < {least}", f"below {schema['minimum']}")
        if "pattern" in schema:
            search = self.constant(re.compile(schema["pattern"]).search)
            problem(inside, f"not {search}({value})", "does not match")
        if kind == "object":
            for name in schema.get("required", ()):
                problem(inside, f"{self.constant(name)} not in {value}", f"no {name}")
            known = schema.get("properties", {})
            for name, part in known.items():
                key, inner = self.constant(name), f"v{len(self.lines)}"
                self.line(inside, f"if {key} in {value}:")
                self.line(inside + 1, f"{inner} = {value}[{key}]")
                self.part(part, inner, f"{at}.{name}", inside + 1)
            if self.closed:
                names, text = self.constant(frozenset(known)), self.constant(f"{at}: unexpected ")
                self.line(inside, f"problems += [{text} + n for n in {value} if n not in {names}]")
        if kind == "array" and "items" in schema:
            inner = f"v{len(self.lines)}"
            self.line(inside, f"for {inner} in {value}:")
            self.part(schema["items"], inner, f"{at}[]", inside + 1)


def compile_schema(schema: dict[str, Any], *, closed: bool = False) -> Check:
    """Turn a schema into a function that returns the problems of a value.

    Knows ``type``, ``properties``, ``required``, ``items``, ``enum``, ``minimum`` and ``pattern``.
    With ``closed``, properties that the schema does not name are a problem. Raises
    :class:`ValueError` for an unknown type and :class:`re.error` for a bad pattern.

    Like most fast validators it writes a Python function and compiles that. Nothing of the schema
    gets into the source: its names and values are constants beside it.
    """
    writer = _Writer(closed)
    writer.part(schema, "v0", "$", 1)
    writer.line(1, "return problems")
    names = dict(writer.constants)
    exec(compile("\n".join(writer.lines), "<schema>", "exec"), names)
    return names["check"]


def schema(number: int) -> dict[str, Any]:
    """The schema of one record of the synthetic data; ``number`` makes it a different one."""
    return {
        "type": "object",
        "required": ["id", "name", "group"],
        "properties": {
            "id": {"type": "integer", "minimum": number},
            "name": {"type": "string", "pattern": f"^.{{{number % 5},}}$"},
            "group": {"type": "string", "enum": [f"group-{n}" for n in range(40)]},
            "score": {"type": "number" if number != 7 else "decimal", "minimum": 5},
            "active": {"type": "boolean"},
            "note": {"type": "string"},
        },
    }


@dataclass(frozen=True)
class Outcome:
    verdicts: list[list[str]]
    compiled: int


def _with(make: Callable[[Callable[..., Check]], Any]) -> Callable[[list[dict[str, Any]]], Outcome]:
    def run(rows: list[dict[str, Any]]) -> Outcome:
        compiled = 0

        def compile(source: dict[str, Any], *, closed: bool) -> Check:
            nonlocal compiled
            compiled += 1
            return compile_schema(source, closed=closed)

        cache, verdicts = make(compile), []
        for number, row in enumerate(rows):
            try:
                check = cache.get(schema(number % 10), closed=number % 20 >= 10)
            except ValueError as error:
                verdicts.append([str(error)])
            else:
                verdicts.append(check(row))
        return Outcome(verdicts, compiled)

    return run


SUITE = Suite(
    technique="caching.compiled_cache",
    variants=(
        Variant("compile each time", _with(CompiledEachTime)),
        Variant("compiled once", _with(CompiledCache)),
    ),
    datasets={
        "small": lambda: records(50),
        "medium": lambda: records(200),
        "large": lambda: records(600),
    },
    equivalent=lambda expected, result: expected.verdicts == result.verdicts,
    observe=lambda r: {"compiled": r.compiled},
    notes="ten schemas with two settings each; making the schema and checking the row are part of "
    "the time. re keeps compiled patterns itself, for both variants",
)
