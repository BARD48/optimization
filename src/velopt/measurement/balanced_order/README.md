# Balanced orders

`measurement.balanced_order`

## Problem

Four variants are compared, and each run leaves something behind for the next one: warm files, a heap that
has grown, a processor that has slowed down because of the heat. Rotating the variants is fair to their
places, but in every rotation B comes right after A. If A leaves a mess, only B pays for it.

## When to use it

- Three or more variants are compared in one session.
- A run can influence the next one, and you cannot rule it out by fresh processes or pauses.
- There is time for as many rounds as variants, or twice as many.

## Approach

Use a Williams design: a Latin square in which each variant stands once in each place, and follows each
other variant once. What A leaves behind then hits B, C and D alike.

## Baseline implementation

[baseline.py](baseline.py) rotates the variants by one place for each round.

## Optimized implementation

[optimized.py](optimized.py):

1. The first order is a zigzag through the numbers: 0, 1, n-1, 2, n-2, and so on. The steps between
   neighbours are all different, counted modulo n.
2. Adding 1 to all numbers, modulo n, gives the next order. As all steps are different, each pair of
   neighbours appears once.
3. For an odd number the steps are not all different, so the same orders are added backwards. Then each
   pair appears twice.

## Usage

```python
from velopt.measurement import balanced_orders

for order in balanced_orders(["old", "new", "new, no cache", "library"]):
    for variant in order:
        print(variant, end="; ")  # run the variant and keep its time
    print()  # a pause, or a warm-up that is not counted
```

## Benchmark

```bash
velopt bench measurement.balanced_order --quick
```

All variants cost the same, but what runs right after the first one costs more. `false_difference_pct` is
the difference that the means then show between two equal variants.

## Time complexity

O(n²) to make the orders: n orders of n variants, or 2n for an odd n.

## Space complexity

O(n²).

## Trade-offs

- It needs whole rounds. If each run takes minutes and there are nine variants, that is 162 runs.
- For two variants it gives A B, B A. [mirrored_order](../mirrored_order/README.md) does the same and also
  cancels a steady drift within each round.
- A fresh process for each run removes most traces at the source
  ([fresh_process_run](../fresh_process_run/README.md)). Balance is for what is left.

## Limitations

- Only the direct predecessor is balanced, not what ran two places before.
- No variant follows itself. One that slows its successor down does not pay for it, and so still looks a
  little better than the others; with more variants this gets smaller.
- The last run of an order and the first one of the next are neighbours too, and these pairs are not
  balanced. Put a pause or a warm-up run between the orders.
- Stopping in the middle loses the balance.
- `ValueError` without variants. A pure function; the variants may be any objects, equal ones too.

## Tests

`tests/measurement/balanced_order` counts places and neighbours for every number of variants up to 40, and
covers one variant, two, equal objects and empty input.
