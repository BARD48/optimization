"""Prune the schema of a small tool description."""

from __future__ import annotations

import json

from velopt.serialization.prune_schema import baseline, prune_schema

SCHEMA = {
    "title": "Search",
    "type": "object",
    "properties": {
        "title": {"title": "Title", "type": "string", "examples": ["report"]},
        "range": {"title": "Range", "$ref": "#/$defs/Range"},
        "mode": {"title": "Mode", "enum": ["exact", "loose"]},
    },
    "required": ["title"],
    "$defs": {
        "Range": {"title": "Range", "type": "array", "items": {"$ref": "#/$defs/Day"}},
        "Day": {"title": "Day", "type": "string", "format": "date"},
        "Left over": {"title": "Left over", "type": "object"},
    },
}


def main() -> None:
    full, small = baseline.prune_schema(SCHEMA), prune_schema(SCHEMA)
    print(f"as generated: {len(json.dumps(full))} characters")
    print(f"pruned:       {len(json.dumps(small))} characters")
    print(json.dumps(small, indent=2))
    print("the property called 'title' is still there:", "title" in small["properties"])
    try:
        prune_schema(SCHEMA, drop=["required"])
    except ValueError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
