"""Compile schemas and patterns that arrive again and again, valid and invalid ones."""

from __future__ import annotations

import re

from velopt.caching.compiled_cache import CompiledCache
from velopt.caching.compiled_cache.benchmark import compile_schema


def main() -> None:
    schemas = CompiledCache(compile_schema)
    for value in ({"age": 30}, {"age": -1}, {"age": 30, "name": "Ada"}):
        # A new dictionary each time, as it would come out of a request.
        schema = {"type": "object", "properties": {"age": {"type": "integer", "minimum": 0}}}
        print(f"{value}: {schemas.get(schema, closed=True)(value) or 'valid'}")
    print(f"counters: {schemas.stats()}")

    patterns = CompiledCache(re.compile)
    print(f"'A' matches 'a': {bool(patterns.get('a').match('A'))}")
    print(f"without regard to case: {bool(patterns.get('a', flags=re.IGNORECASE).match('A'))}")
    for _ in range(2):
        try:
            patterns.get("(open")
        except re.error as error:
            print(f"invalid: {error}")
    print(f"counters: {patterns.stats()}")


if __name__ == "__main__":
    main()
