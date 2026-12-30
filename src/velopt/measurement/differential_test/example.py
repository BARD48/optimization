"""A faster way to merge sorted lists passes the examples. Is it right?"""

from __future__ import annotations

import random

from velopt.measurement.differential_test import baseline, compare_functions


def merge(left: list[int], right: list[int]) -> list[int]:
    return sorted(left + right)


def fast_merge(left: list[int], right: list[int]) -> list[int]:
    if left and right and left[-1] <= right[0]:
        return left + right
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        if left[i] < right[j]:
            out.append(left[i])
            i += 1
        else:
            if left[i] == right[j]:  # the mistake: equal numbers are merged into one
                i += 1
            out.append(right[j])
            j += 1
    return out + left[i:] + right[j:]


def two_sorted_lists(pick: random.Random) -> tuple[list[int], list[int]]:
    left, right = (sorted(pick.choices(range(100), k=pick.randrange(12))) for _ in range(2))
    return left, right


def main() -> None:
    examples = [([1, 3], [2, 4]), ([1, 2], [3]), ([], [1]), ([5], [])]
    print("examples pass:", baseline.same_on_examples(merge, fast_merge, examples))
    difference = compare_functions(merge, fast_merge, two_sorted_lists)
    if difference is None:
        print("no difference was found")
    else:
        print(f"input number {difference.inputs_tried} differs: {difference.first_found}")
        print(f"after {difference.shrinks_tried} attempts to make it smaller:")
        print(f"  {difference}")


if __name__ == "__main__":
    main()
