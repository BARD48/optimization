"""Three fetches of a page: noise, noise, then a real change."""

from __future__ import annotations

import re

from velopt.indexing.normalized_change_key import ChangeKey


def text_of(raw: bytes) -> str:
    text = re.sub(r"<!--.*?-->|<[^>]*>", " ", raw.decode(), flags=re.DOTALL)
    return " ".join(text.split())


def main() -> None:
    keys = ChangeKey(text_of, version="text-1")
    fetches = [
        b"<p class='a' id='1'>Opening hours 9-17</p><!-- 10:00 -->",
        b"<p id='1' class='a'>Opening hours 9-17</p><!-- 11:00 -->",
        b"<p id='1' class='a'>Opening hours 9-18</p><!-- 12:00 -->",
    ]
    previous = None
    for number, raw in enumerate(fetches, 1):
        verdict = keys.check(raw, previous)
        previous = verdict.key
        print(f"fetch {number}: changed={verdict.changed} ({verdict.why})")


if __name__ == "__main__":
    main()
