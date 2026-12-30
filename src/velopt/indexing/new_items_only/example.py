"""Three passes over a pool that grows once."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.indexing.new_items_only import Rescorer


def main() -> None:
    query = {"red", "round", "sweet"}

    def score_many(texts: Sequence[str]) -> list[float]:
        print(f"  scoring {len(texts)}: {list(texts)}")
        return [len(query & set(text.split())) / len(query) for text in texts]

    rescorer = Rescorer(score_many)
    pool = ["red round ball", "sweet pear", "blue box"]
    for title, more in (("first pass", []), ("wider pass", ["sweet red cherry"]), ("again", [])):
        pool += more
        print(title)
        for text, score in rescorer.rank(pool):
            print(f"    {score:.2f}  {text}")
    print(f"{rescorer.scored} items scored in {rescorer.calls} calls for three passes")


if __name__ == "__main__":
    main()
