"""Three shelves of a made-up language, a query typed without accents, and a reader of two."""

from __future__ import annotations

from velopt.indexing.corpus_spelling import SpellingMap, restore_from_sample


def main() -> None:
    shelves = {
        "public": ["the mölu grows", "a mölu and a tåsk", "mölu again"],
        "team": ["the tåsk is done", "one tåsk left"],
        "private": ["the zørvan plan", "zørvan and more"],
    }
    spellings = SpellingMap()
    for shelf, texts in shelves.items():
        for number, text in enumerate(texts):
            spellings.add((shelf, number), text, scope=shelf)

    query = "Molu task zorvan"
    for readable in (("public", "team"), ("public", "team", "private")):
        found = spellings.restore(query, scopes=readable)
        print(f"{'+'.join(readable):20} {query!r} -> {found.spelled!r}")
    print("sample of hits:", restore_from_sample(query, shelves["public"]).spelled)
    print("already accented, left alone:", spellings.restore("mölu task", scopes=shelves).spelled)


if __name__ == "__main__":
    main()
