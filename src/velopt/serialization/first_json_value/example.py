"""Take the data out of an answer written for people."""

from __future__ import annotations

from velopt.serialization.first_json_value import (
    JsonSearchError,
    TruncatedJson,
    baseline,
    first_json_value,
)

ANSWER = """Here is the result {as asked}:

```json
{"title": "Use } and ] with care", "tags": ["a", "b"], "size": {"w": 3, "h": 4}}
```

Let me know if you need more [details]."""


def main() -> None:
    print(f"found: {first_json_value(ANSWER)}")
    cut = ANSWER[: ANSWER.index(', "size"') + 9]
    print(f"the same answer, cut off: ...{cut[-24:]}")
    print(f"  trying slices finds a piece: {baseline.first_json_value(cut)}")
    try:
        first_json_value(cut)
    except TruncatedJson as error:
        print(f"  this search says: {error}")
    try:
        first_json_value('{"mode": "a", "mode": "b"}', unique_names=True)
    except JsonSearchError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
