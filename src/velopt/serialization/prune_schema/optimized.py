"""Make a JSON Schema smaller without changing what it accepts.

Generated schemas carry a title for every field, examples, comments and definitions that nothing
refers to. If a schema travels with every request, leave these out once, when it is registered.
"""

from __future__ import annotations

import copy
from collections.abc import Collection, Iterator, Mapping
from itertools import pairwise
from typing import Any
from urllib.parse import unquote

#: Keywords that describe and never decide. Only these, and names that begin with ``x-``, can be
#: left out.
ANNOTATIONS = frozenset(
    ("title", "description", "examples", "example", "$comment", "default",
     "deprecated", "readOnly", "writeOnly")
)  # fmt: skip
#: Keywords whose value maps names of the user's choice to schemas.
_NAMED = frozenset(
    ("properties", "patternProperties", "$defs", "definitions", "dependentSchemas", "dependencies")
)
#: Keywords whose value is a schema or a list of schemas.
_NESTED = frozenset(
    ("allOf", "anyOf", "oneOf", "not", "if", "then", "else", "items", "prefixItems", "contains",
     "additionalItems", "unevaluatedItems", "additionalProperties", "unevaluatedProperties",
     "propertyNames", "contentSchema")
)  # fmt: skip
_REFERENCES = ("$ref", "$dynamicRef", "$recursiveRef")


def _clean(schema: Any, drop: Collection[str]) -> Any:
    """A copy without the dropped keywords. Values that are data, not schemas, are only copied."""
    if isinstance(schema, list):
        return [_clean(part, drop) for part in schema]
    if not isinstance(schema, dict):
        return schema  # true, false, or a name in the list form of "dependencies"
    result = {}
    for keyword, value in schema.items():
        if keyword in drop:
            continue
        if keyword in _NAMED and isinstance(value, dict):
            result[keyword] = {name: _clean(part, drop) for name, part in value.items()}
        elif keyword in _NESTED:
            result[keyword] = _clean(value, drop)
        else:
            result[keyword] = copy.deepcopy(value)
    return result


def _references(part: Any) -> Iterator[str]:
    """Every reference in a part, wherever it stands. One too many does no harm."""
    waiting = [part]
    while waiting:
        part = waiting.pop()
        if isinstance(part, dict):
            yield from (part[key] for key in _REFERENCES if isinstance(part.get(key), str))
            waiting.extend(part.values())
        elif isinstance(part, list):
            waiting.extend(part)


def _path(reference: str) -> list[str] | None:
    """The names in a reference such as ``#/$defs/a~1b``, or ``None`` if it is of another kind."""
    if reference != "#" and not reference.startswith("#/"):
        return None
    names = unquote(reference).split("/")[1:]
    return [name.replace("~1", "/").replace("~0", "~") for name in names]


def _drop_unused(schema: dict[str, Any]) -> None:
    """Remove definitions at the top that nothing refers to, directly or through others."""
    kinds = [kind for kind in ("$defs", "definitions") if isinstance(schema.get(kind), dict)]
    waiting = [value for keyword, value in schema.items() if keyword not in kinds]
    waiting.append({key: schema[key] for key in _REFERENCES if key in schema})
    used: set[tuple[str, str]] = set()
    while waiting:
        for reference in _references(waiting.pop()):
            path = _path(reference)
            if path is None or (len(path) == 1 and path[0] in kinds):
                return  # by an identifier, an anchor, or all at once: keep everything
            if len(path) >= 2 and path[0] in kinds and (path[0], path[1]) not in used:
                used.add((path[0], path[1]))
                waiting.append(schema[path[0]].get(path[1]))
    for kind in kinds:
        schema[kind] = {name: part for name, part in schema[kind].items() if (kind, name) in used}
        if not schema[kind]:
            del schema[kind]


def prune_schema(
    schema: Mapping[str, Any], *, drop: Collection[str] = ("title", "examples", "$comment")
) -> dict[str, Any]:
    """Return a smaller copy of a JSON Schema that accepts the same documents.

    Left out are the keywords in ``drop``, at every depth where a schema can stand, and the
    definitions under ``$defs`` and ``definitions`` at the top that no reference reaches, directly
    or through other definitions.

    Kept are all keywords that decide, all unknown keywords, and everything that only looks like a
    keyword: a property called ``title``, or ``{"title": 1}`` inside ``const``, ``enum`` or
    ``default``. Every reference that had a target still has it: a keyword that a reference leads
    through is not dropped, and if a reference is not a path inside this schema (an anchor, an
    identifier, another document), all definitions stay.

    ``drop`` may name the members of ``ANNOTATIONS`` and names that begin with ``x-``. Dropping
    ``description`` or ``default`` saves more, but readers such as people and models use them.

    The schema is not changed, and the result shares nothing with it. Raises ``ValueError`` if
    ``drop`` names any other keyword or the schema is not an object. Call it once for each schema,
    not once for each request.
    """
    if not isinstance(schema, Mapping):
        raise ValueError(f"the schema is {type(schema).__name__}, not an object")
    if isinstance(drop, str):
        raise ValueError("drop is a collection of keywords, not one string")
    wrong = [word for word in drop if word not in ANNOTATIONS and not word.startswith("x-")]
    if wrong:
        raise ValueError(f"these keywords may decide what is valid: {', '.join(sorted(wrong))}")
    needed = {
        word
        for reference in _references(dict(schema))
        for before, word in pairwise(["", *(_path(reference) or [])])
        if before not in _NAMED
    }
    result: dict[str, Any] = _clean(dict(schema), set(drop) - needed)
    _drop_unused(result)
    return result
