# Labels that find their place again

`measurement.reanchored_labels`

## Problem

A test set names the expected items by identifiers, and the identifiers change when the data is
imported again, or cut into pieces in a new way. Every variant under test then scores zero, and the
differences between them vanish. Nothing says that the labels are the fault.

## When to use it

- A test set was labelled once and the data is imported again from time to time.
- The labelled passage, or the whole item, can be stored with each label.
- Items are text.

## Approach

First map an old item to the present one with the same content digest. Otherwise take several runs
of words spread over the labelled passage, find candidates through an index of word sequences and
verify each run literally. Accept the items that hold at least a given share of the runs. Keep the
old identifiers, record how each label was found, and list what could not be resolved.

## Baseline implementation

[baseline.py](baseline.py) checks the answers against the identifiers in the test set.

## Optimized implementation

[optimized.py](optimized.py):

1. `Label` holds the case, the old identifier, the passage and the digest of the whole item.
2. `reanchor` returns an `Anchor` for every label: by `digest`, by `passage`, `ambiguous` or
   `unresolved`, with the share of the passage that was found.
3. A passage in several items gives all of them, or, with `several="ambiguous"`, is marked
   ambiguous where one item adds nothing to another.
4. `score_answers` never counts an unresolved label as passed.
5. `compare_scores` compares two variants on the labels resolved for both and says `undecided` when
   too many are unresolved.

## Usage

```python
from velopt.measurement import Label, compare_scores, content_digest, reanchor, score_answers

old = "Books can be borrowed for four weeks and renewed twice at the desk."
labels = [Label("loans", "17", old, content_digest(old))]
items = {"a9": "New: " + old}

anchors = reanchor(labels, items)
print(anchors[0].how, anchors[0].ids)
before = score_answers(anchors, {"loans": []})
after = score_answers(anchors, {"loans": ["a9"]})
print(compare_scores(before, after).verdict)
```

The step is repeated after each import from the same labels, which keep the old identifiers. Run the
example with `velopt demo measurement.reanchored_labels`.

## Benchmark

```bash
velopt bench measurement.reanchored_labels --quick
```

Items are imported again: some unchanged, some cut in two, some with words around them, some
replaced by other text. `hits` shows what each way sees of the same answers, `unresolved` the labels
whose content is gone. In `nothing_changed` the identifiers stayed, both ways see the same, and the
search is pure cost.

## Time complexity

O(words of the items + words of the labelled passages) to digest and index, plus the verification
of each window in its candidates: little for text that is not repeated, up to labels × items where
the same words stand everywhere.

## Space complexity

The index of the word runs that the windows hold, and the normalised texts.

## Trade-offs

- Passages must be stored with the labels, from the time when the identifiers were still right.
- A lower `least_share` finds smaller parts of a cut passage and accepts more items that only share
  a heading or a stock sentence with it.
- More and shorter windows survive more edits and match more by chance.
- `measurement.comparable_runs` checks that two runs are of the same kind,
  `measurement.fail_closed_gate` that a gate has its figures, and `memory.digest_not_payload` is the
  idea behind the digest.

## Limitations

- A rewritten passage with the same meaning is not found. That is on purpose.
- A literal match does not prove that the item still answers the case: a new word such as "not" next
  to the passage changes its meaning.
- A part of a cut passage that holds less than `least_share` of the windows is not named. With a
  single window, a cut through it loses the label.
- A passage that is copied into many items makes all of them right answers. Use
  `several="ambiguous"` if only one of them is.
- With `several="ambiguous"`, overlapping pieces where one holds nothing of its own are ambiguous.
- Words are divided at white space. Text without spaces between words cannot be searched this way.
- Hits over resolved labels say nothing about the others: the labels that are lost may be the hard
  ones. Keep `most_unresolved` low and label again.
- Pure functions, safe from any thread. Deterministic.

## Tests

`tests/measurement/reanchored_labels` compares with a search through all items on random small
texts, covers digests, copies, cut and edited passages, short passages, several ways of choosing,
scores with unresolved labels and the undecided verdict.
