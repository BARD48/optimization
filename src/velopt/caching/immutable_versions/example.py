"""Ask for a published version and a draft, try to change the shared object, break the promise."""

from __future__ import annotations

import json

from velopt.caching.immutable_versions import VersionConflict, VersionedCache, thaw


def main() -> None:
    expanded: list[str] = []

    def expand(content: str | bytes) -> dict[str, object]:
        expanded.append(str(content))
        return json.loads(content)

    cache = VersionedCache(expand)
    text = '{"steps": ["read", "write"]}'
    for _ in range(3):
        cache.get("import", 1, text, published=True)
    print(f"published version, three requests: expanded {len(expanded)} time")
    for _ in range(3):
        cache.get("import", 2, text, published=False)
    print(f"draft, three requests:             expanded {len(expanded) - 1} times")

    shared = cache.get("import", 1, text, published=True)
    try:
        shared["steps"] = ()
    except TypeError as error:
        print(f"changing the shared object: {error}")
    mine = thaw(shared)
    mine["steps"].append("mail")
    print(f"a copy of my own: {mine}; the shared one: {dict(shared)}")
    try:
        cache.get("import", 1, '{"steps": []}', published=True)
    except VersionConflict as error:
        print(f"conflict: {error}")


if __name__ == "__main__":
    main()
