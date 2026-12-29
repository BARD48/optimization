# A set of allowed word forms

`indexing.variant_set`

## Problem

A search word should also find its plural and a few other endings. The check compares every search
word with every word of the text, for every ending and in both directions, and runs again for each
text.

## When to use it

- A short list of allowed endings is all the word knowledge you need.
- The same search words meet many texts, or long ones.
- Full stemming is not wanted, because it joins words that should stay apart.

## Approach

Turn the question around. Do not ask each word of the text "are you a form of this?"; write down all
forms the search words may have. They are few: the word, the word with each ending, and the word
without its own ending. Matching is then an intersection of two sets.

## Baseline implementation

[baseline.py](baseline.py) compares pair by pair with `startswith` and `endswith`.

## Optimized implementation

[optimized.py](optimized.py) builds a dictionary from each form to the search words it stands for:

1. the word itself,
2. the word plus each ending, if the word is long enough to be a stem,
3. the word without an ending it has, if enough letters are left.

`matches` intersects the dictionary's keys with the words of a text and returns pairs. `any` only
asks whether the two have something in common.

## Usage

```python
from velopt.indexing import VariantMatcher

matcher = VariantMatcher(["apple", "boxes"], suffixes=["s", "es"])
assert matcher.matches(["one", "box", "of", "apples"]) == {("apple", "apples"), ("boxes", "box")}
assert not matcher.any(["pear"])
```

## Benchmark

```bash
velopt bench indexing.variant_set --quick
```

Eight search words with six endings against many texts of forty words. The sets of pairs must be
equal.

## Time complexity

Building: O(w × s) for w words and s endings. Matching: O(t) for t words of a text, whatever w and s
are. Pair by pair it is O(w × s × t).

## Space complexity

O(w × s) forms. A set of the text's words is not needed; any iterable will do.

## Trade-offs

- For one word and one short text the comparison is as good.
- Endings are added and cut off as they are. "city" and "cities" need the suffix rule "y" to
  "ies", which this cannot express; give both words instead.
- A long list of endings multiplies the forms.
- The variants can also be applied on the query side, as one pattern that accepts every form.
  Stored values then need no normalisation, but an index on them does not help the search.

## Limitations

- "walks" and "walked" do not match each other, because neither is the other plus an ending. Add
  "walk" to the search words if they should.
- `min_stem` counts the letters without the ending. A shorter word matches only itself.
- `ValueError` is raised for an empty suffix and for `min_stem` below one.
- Words are compared exactly: fold case and accents before.
- Immutable after construction; threads may share it.

## Tests

`tests/indexing/variant_set` compares with the pairwise check on random words over a tiny alphabet,
where endings overlap, and covers both directions, the least stem length and repeated words.
