# Prepared query

`indexing.prepared_query`

## Problem

A scoring function takes a query and a text, folds and splits both, sorts the words into kinds,
builds a pattern and compares. Called for a thousand candidates it prepares the same query a
thousand times.

## When to use it

- One query meets many candidates, and the comparison starts with normalising text.
- The same candidates come back for other queries: their side can be kept too.
- Profiles show folding, splitting or pattern building inside a loop over candidates.

## Approach

Split the function along its inputs. What depends only on the query is computed once per query.
What depends only on the item is computed once per item. Only the comparison itself stays in the
loop.

## Baseline implementation

[baseline.py](baseline.py) is `score(query, item)`, written as one readable function, and a loop
that calls it.

## Optimized implementation

[optimized.py](optimized.py):

1. `Prepared(query)` folds and splits the query, separates numbers from words and compiles the
   pattern for "these words, in order, close together".
2. `prepare_item(text)` keeps a text's words as a set and as one string with spaces around each
   word. "Is a word of" is then a set lookup, and "begins a word of" is a substring search for a
   space and the word.
3. `Prepared.score` compares the two. It tries the pattern only when every word of the query is
   present, because it cannot match otherwise.

The scoring here is an example: near, words, beginnings, numbers. Put your own signals in the same
three places.

## Usage

```python
from velopt.indexing import Prepared, prepare_item, score_all

texts = ["Energy report 2024", "Reporting on energy", "Garden club"]
scores = score_all("energy report", texts)
assert scores[0].near and scores[1].beginnings == 1 and scores[2].total == 0

items = [prepare_item(text) for text in texts]  # keep these for the next query
assert Prepared("garden").score(items[2]).words == 1
```

## Benchmark

```bash
velopt bench indexing.prepared_query --quick
```

Three queries against the same texts: both sides from scratch for each pair, the query prepared,
and both sides prepared. Scores are compared field by field.

## Time complexity

For q query words, n items of w words: preparing costs O(q + n × w) once; comparing is O(q) set
lookups and at most one search of the text per word. The baseline adds the preparation of the
query and of the item to each of the n comparisons.

## Space complexity

O(q) for the query. A kept item holds its folded text and a set of its words, which is more than
the text itself; without keeping items, only one is alive at a time.

## Trade-offs

- With one candidate per query there is nothing to share.
- Kept items cost memory and must be rebuilt when their text changes.
- If the comparison itself is the expensive part, preparing saves little; look at bounds that avoid
  comparisons instead.
- The logic lives in three places instead of one function. Keep the plain function as the test's
  reference.

## Limitations

- Words are runs of `\w` after NFKC normalisation and case folding. There is no stemming.
- An empty query, or one of punctuation only, scores zero everywhere.
- `score_all` raises whatever the item iterator raises; nothing is kept between calls.
- `Prepared` and `ItemFeatures` do not change after they are built, so threads may share them.

## Tests

`tests/indexing/prepared_query` compares every field with the plain function on random texts and on
hard cases (repeated words, numbers, accents, symbols, empty sides), and counts how often texts are
folded.
