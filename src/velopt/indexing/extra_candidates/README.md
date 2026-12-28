# One extra list of candidates

`indexing.extra_candidates`

## Problem

A query exists in two wordings: as it was typed, and as it was rewritten for the search. Because the
rewriting may have lost something, both are searched completely, with all sources and the scoring,
and the results are merged. Every query costs twice as much, also when both say the same.

## When to use it

- The candidates come from several sources and are fused by rank.
- One of the sources is cheap, such as a lookup by words.
- The second wording is mostly a repetition of the first one.

## Approach

Compare the two wordings first. If the second one has no further word with content, the search with
the first is enough. Otherwise ask the cheap source once with the second wording, and let its list
take part in the one fusion that happens anyway. Reserve places for what the first wording found,
so that the addition cannot make the result worse.

## Baseline implementation

[baseline.py](baseline.py) searches and scores with the first wording, then with the second one, and
keeps the better score of each candidate.

## Optimized implementation

[optimized.py](optimized.py):

1. Each source is asked once with the first wording.
2. `lost_words` lists the words of the other wording that the first one lacks. `ignore` takes out
   those without content.
3. If any are left, `extra` is asked once with the other wording.
4. The lists are fused by reciprocal rank: a candidate gets 1 / (`constant` + rank) from each list
   it is in.
5. The best `keep` candidates of the fusion **without** the extra list are certain to stay. The
   first `keep` of the extra list are certain to come in, as far as there is room. The other places
   go to the best of the fusion with all lists.

The second group is needed because the extra source finds most of the old candidates again. They get
points from it twice, and would otherwise push out the one new candidate it was asked for.

The caller scores the candidates once.

## Usage

```python
from velopt.indexing import fused_search

by_word = {"filter": ["guide", "order form"], "x200": ["x200 sheet"]}


def lookup(text):
    return [name for word in text.lower().split() for name in by_word.get(word, [])]


found = fused_search("filter", [lookup], other="the X200 filter", extra=lookup, ignore={"the"})
assert found.lost == ("x200",)
assert set(found.candidates) == {"guide", "order form", "x200 sheet"}
assert not fused_search("filter", [lookup], other="The filter", extra=lookup, ignore={"the"}).lost
```

| Argument | Meaning |
|---|---|
| `other`, `extra` | the second wording, and the source that is asked with it |
| `ignore` | words without content, in lower case |
| `keep` | so many of the best candidates of each wording are in the result in any case; default 10 |
| `limit` | how many candidates are returned at most; default 30 |
| `constant` | how much the top ranks count; a small one favours them more; default 60 |

## Benchmark

```bash
velopt bench indexing.extra_candidates --quick
```

Made-up questions, half of which were shortened by the one name that leads to the wanted document.
Both ways must find it for the same questions. `full_scans` and `candidates_scored` count the
expensive work.

## Time complexity

One search instead of two, plus at most one call of the cheap source. The fusion is O(c log c) for c
candidates.

## Space complexity

O(c).

## Trade-offs

- A second complete search also finds what only the costly sources find for the second wording. This
  finds less when the two wordings have quite different meanings.
- If the rewriting keeps every word and changes their order or grammar, the condition says that
  nothing was lost. For a search by meaning that may be wrong.
- The condition compares words. A translation shares hardly any, so the extra list is always asked
  for; that is cheap and usually right.

## Limitations

- Words are runs of letters and digits without upper case. Inflected forms count as different, which
  errs on the side of asking.
- A fused score says nothing about quality. It only orders candidates for the next stage.
- Equal scores are ordered by the order of the sources and by rank. The result is as repeatable as
  the lists are.
- `ValueError` unless 0 <= `keep` <= `limit` and `constant` >= 0. Exceptions of a source are passed
  on; if the extra one may fail, wrap it to return an empty list.
- The sources are asked one after the other. If they wait for a service, ask them concurrently
  before, and pass functions that return the lists.
- No state is kept; as safe for threads as the sources are.

## Tests

`tests/indexing/extra_candidates` checks on random lists that nothing certain is displaced, compares
the fusion with exact fractions, and covers the condition, ties, repeats, limits and how often each
source is asked.
