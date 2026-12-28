"""A question was shortened, and the shortening lost a word."""

from __future__ import annotations

from velopt.indexing.extra_candidates import fused_search

BY_MEANING = {"replace filter": ["filter guide", "pump guide", "spare parts"]}
BY_WORD = {"filter": ["filter guide", "order form"], "x200": ["x200 sheet", "filter guide"]}


def main() -> None:
    def meaning(text: str) -> list[str]:
        print(f"  search by meaning: {text!r}")
        return BY_MEANING[text]

    def word(text: str) -> list[str]:
        print(f"  search by word:    {text!r}")
        return [name for part in text.lower().split() for name in BY_WORD.get(part, [])]

    for original in ("How do I replace the filter?", "How do I replace the X200 filter"):
        print(original)
        found = fused_search(
            "replace filter",
            [meaning, word],
            other=original,
            extra=word,
            ignore={"how", "do", "i", "the"},
            keep=2,
            limit=5,
        )
        print(f"  lost: {', '.join(found.lost) or 'nothing'}")
        print(f"  candidates: {', '.join(found.candidates)}")


if __name__ == "__main__":
    main()
