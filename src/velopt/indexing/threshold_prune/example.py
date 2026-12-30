"""Score job offers and see which parts are computed for which offer."""

from __future__ import annotations

from velopt.indexing.threshold_prune import ScorePart, score_above

Offer = dict[str, int]


def main() -> None:
    offers = [
        {"id": 1, "distance": 3, "pay": 9},
        {"id": 2, "distance": 80, "pay": 10},
        {"id": 3, "distance": 10, "pay": 5},
        {"id": 4, "distance": 95, "pay": 2},
    ]
    looked_into: list[int] = []

    def details(offer: Offer) -> float:
        """Stands for something slow: a long text, a remote call."""
        looked_into.append(offer["id"])
        return offer["id"] % 3

    parts = [
        ScorePart[Offer]("near", 5.0, lambda offer: 5.0 - offer["distance"] / 20),
        ScorePart[Offer]("pay", 5.0, lambda offer: offer["pay"] / 2),
        ScorePart[Offer]("details", 2.0, details),
    ]
    for item, score in score_above(offers, parts, threshold=8.0):
        print(f"offer {item['id']}: {score:.2f}")
    print(f"details read for offers {looked_into} of {[offer['id'] for offer in offers]}")


if __name__ == "__main__":
    main()
