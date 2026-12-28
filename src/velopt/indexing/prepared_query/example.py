"""Score a few titles against a query, and see that the plain function says the same."""

from __future__ import annotations

from velopt.indexing.prepared_query import Prepared, baseline, prepare_item, score_all

TITLES = [
    "Annual Report 2024: Water and Energy",
    "Reporting on energy, a guide",
    "Energy report for the year 2024",
    "Minutes of the garden club",
]


def main() -> None:
    query = "energy REPORT 2024"
    scores = score_all(query, TITLES)
    for title, score in sorted(zip(TITLES, scores, strict=True), key=lambda pair: -pair[1].total):
        print(f"{score.total:5.2f}  near={score.near!s:5}  {title}")
    print(f"same as the plain function: {scores == baseline.score_all(query, TITLES)}")
    kept = [prepare_item(title) for title in TITLES]
    again = [round(Prepared("garden").score(item).total, 2) for item in kept]
    print(f"another query, texts not split again: {again}")


if __name__ == "__main__":
    main()
