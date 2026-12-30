# Restore lost letters from the collection

`indexing.corpus_spelling`

## Problem

People type without accents and other special letters. A search that folds the letters still finds
texts, but the stages that depend on exact spelling get a damaged query. Asking a dictionary service
or a language model about every query is slow, and neither knows the names of your own texts.

## When to use it

- Texts of the collection are mostly written correctly and queries often are not.
- Some stage depends on the exact spelling: an exact index, a ranking of phrases, a model.
- The words that matter are names and terms that no general dictionary has.

## Approach

The collection is its own dictionary. Keep, for the folded form of each word, the spellings that
occur and how often. If a query has no special letter at all, take for each word the spelling that
clearly wins. Send that query to the spelling-sensitive stages and the folded one to the folded
stage.

Count only what the caller may read. A table over all texts would give back a spelling that exists
only in a text of somebody else: whoever types "zorvan" and gets "zørvan" has learned that such a
word is stored somewhere. There is no such table in this module.

## Baseline implementation

[baseline.py](baseline.py) reads all permitted texts again for each query.

## Optimized implementation

[optimized.py](optimized.py):

1. `restore_from_sample(query, texts)` counts in a few texts that the caller may read, such as the
   first hits of the folded search. It keeps nothing. **This is the safe way** when rights are set
   per document.
2. `SpellingMap` holds counts per scope, a group of documents with the same readers. `add` and
   `remove` keep them right, and `restore` sums only the scopes it is given.
3. A query with any special letter is left as it is: its writer can type them.
4. A word is changed only if one spelling stands in at least `min_count` documents and has at least
   `min_share` of the counts. The plain spelling competes like the others and may win.
5. The case of the typed word is kept.
6. `fold_letters` removes accents and writes out letters that Unicode does not split, such as
   dotless, stroked and joined ones. Pass your own `fold` for other rules.

## Usage

```python
from velopt.indexing import SpellingMap, restore_from_sample

spellings = SpellingMap()
spellings.add(1, "the mölu grows", scope="public")
spellings.add(2, "a mölu again", scope="public")

found = spellings.restore("Molu", scopes=["public"])
assert found.spelled == "Mölu" and found.folded == "molu"
assert spellings.restore("Molu", scopes=["other"]).spelled == "Molu"

hits = ["the mölu grows", "a mölu again"]  # hits that this caller may read
assert restore_from_sample("molu", hits).spelled == "mölu"
```

## Benchmark

```bash
velopt bench indexing.corpus_spelling --quick
```

Both variants restore the same queries over texts of a made-up language and must give the same
results. The map is built in every run, so the set with a single query shows that building it for
one question does not pay.

## Time complexity

`add` and `remove` are O(length of the text). `restore` is O(words of the query x scopes read x
spellings of a word). Scanning, and the sample, are O(length of the texts read).

## Space complexity

One counter entry for each spelling in each scope, and for each document the list of its different
spellings, so that it can be removed. The sample keeps nothing.

## Trade-offs

- The map costs memory and must follow every change of the collection. The sample costs no memory
  and follows by itself, but reads some texts for each query and sees only those.
- A sample of hits is biased towards what the folded search ranked first.
- A higher `min_share` changes fewer words and errs less often. A wrong restoration can be worse
  than none; keep the folded stage.

## Limitations

- Each word is judged alone. Two words that differ only in accents, such as a pair of common ones,
  stay as typed unless one clearly dominates; the neighbours are not looked at.
- A query with one special letter is left alone, also if other words lost theirs.
- A scope must really be readable as a whole by everyone who names it. Counting per scope does not
  check any rights: passing the right scopes is the caller's duty.
- The default lower case turns a dotted capital I into "i" and a capital I into "i". For a language
  with a dotless i, pass `lower` and `upper` of your own.
- Documents are counted, not occurrences: a text that repeats a word counts once.
- Words are runs of letters and digits. Languages written without spaces are not split.
- `ValueError` for `min_count` below 1, `min_share` not above 0.5 or above 1, and a negative
  `max_texts`.
- A `SpellingMap` is safe to share between threads.

## Tests

`tests/indexing/corpus_spelling` compares the map with scanning on a generated language under
random additions, replacements and removals, and covers scopes that must not show through, the
thresholds, case, special letters and the bound of the sample.
