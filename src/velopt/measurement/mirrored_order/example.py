"""Two equal variants on a machine that slows down steadily: who gets the blame?"""

from __future__ import annotations

from velopt.measurement.mirrored_order import baseline, compare, mirrored
from velopt.measurement.mirrored_order.benchmark import Machine


def main() -> None:
    print("order of the runs:", " ".join(mirrored(["A", "B"], rounds=2)))
    for title, cost in (("B is equal to A", 1.0), ("B really costs 10% less", 0.9)):
        print(title)
        one = Machine(drift=0.02)
        naive = baseline.compare({"A": one.runs(1.0), "B": one.runs(cost)}, rounds=5)
        print(f"  all A, then all B: B/A = {naive['B']:.3f}")
        two = Machine(drift=0.02)
        result = compare({"A": two.runs(1.0), "B": two.runs(cost)}, rounds=5)
        clear = "every pair agrees" if result.consistent("B") else "the pairs disagree: noise"
        print(f"  mirrored:          B/A = {result.ratio('B'):.3f} ({clear})")


if __name__ == "__main__":
    main()
