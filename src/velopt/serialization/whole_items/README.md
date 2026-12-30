# Whole items

`serialization.whole_items`

## Problem

Search results, log lines or notes go into a message of limited size: a prompt, a notification, a
field of a database. The usual code joins them and cuts the text at the limit. One item breaks off
in the middle, which can turn its meaning round, and all after it disappear without a trace,
however important they are.

## When to use it

- The message is made of items that make sense only as a whole.
- They are not equally important, or not all of them have to be there.
- The reader can ask for something that was left out, if its name is known.

## Approach

Choose items by priority and take each one whole or not at all. Where one is left out, say so in a
few words. Count separators and those words as well, so that the limit really holds.

## Baseline implementation

[baseline.py](baseline.py) joins all texts and takes the first characters.

## Optimized implementation

[optimized.py](optimized.py):

1. Goes through the items from the highest priority down. An item is taken if it fits next to what
   is already there and to the pointers of the others. These may claim at most `pointer_share` of
   the budget.
2. An item that does not fit is skipped, and smaller ones after it still get their chance.
3. Each item left out gets a pointer with its name and size. If there is no room for all pointers,
   the least important ones are only counted in a last line.
4. Everything is put together in the original order.

## Usage

```python
from velopt.serialization import PackItem, pack_whole

items = [
    PackItem("log", "12:00 ok\n" * 100),
    PackItem("contact", "Call Ada, extension 12."),
    PackItem("warning", "Close valve B first!", priority=1),
]
packed = pack_whole(items, 120, separator="\n")
print(packed.text)
print(len(packed.text), packed.whole, packed.pointed)

in_bytes = pack_whole(items, 120, separator="\n", measure=lambda text: len(text.encode()))
shortened = pack_whole(items, 120, separator="\n", cut_mark=" [cut]")
print(in_bytes.whole, shortened.cut)
```

| Argument | Meaning |
|---|---|
| `budget`, `measure` | the limit and its unit; characters unless you say otherwise |
| `pointer`, `more` | functions that word a pointer and the last line |
| `pointer_share` | part of the budget kept free for pointers as long as they need it |
| `cut_mark` | shorten an item that is larger than the whole budget, and end it with this mark |

## Benchmark

```bash
velopt bench serialization.whole_items --quick
```

Notes of very different length go into messages of a fixed size. Where all fit, both texts must be
equal. Elsewhere, both must keep the limit, and an item reported as whole must be there. `broken`
counts items cut in the middle, `not_mentioned` items that vanished.

## Time complexity

O(n log n) for the order, plus O(total length) for measuring. A cut needs O(log m) measurements of
an item with m characters.

## Space complexity

O(n + `budget`). The baseline first joins all texts, however large.

## Trade-offs

- It does more work than a cut, and it needs priorities and names that mean something.
- Some room can stay empty, because the next item does not fit as a whole.
- An important large item can be left out while less important small ones are in. Make its text
  shorter beforehand, or use `cut_mark`.
- If everything always fits, a join is enough.

## Limitations

- `measure` must be additive. The number of characters or bytes is. The number of tokens of a
  language model is only nearly so: leave a margin.
- With a tiny budget not even the last line fits. The text can then be empty; `unnamed` still tells
  what is missing.
- A cut counts characters, so it can separate a letter from a combining accent. It does not know
  words or markup.
- Names are not checked for being unique. A pointer shows them as they are, so do not put secrets
  into them.
- `ValueError` for a negative budget, a share outside 0 to 1, an empty `cut_mark`, or a priority
  that is not a number.
- A pure function; safe for threads.

## Tests

`tests/serialization/whole_items` covers random items and budgets, in characters and in bytes, the
exact limit, order and priority, pointers that do not fit, oversized items with and without a cut,
and empty input.
