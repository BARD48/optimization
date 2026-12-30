# Summary of a growing history

`caching.rolling_prefix`

## Problem

A history grows at its end: a conversation, a log, a list of events. After each addition something
is computed from all of it, a word count, a digest, a set of names. The work grows with the
length, although only the last entry is new. For n additions this adds up to a number of steps
proportional to n².

## When to use it

- Entries are added at the end, and old ones hardly ever change.
- Summaries of two parts can be combined to the summary of both.
- Summarising is expensive compared with hashing the entries.

## Approach

Remember summaries of beginnings, named by a digest of their items. For a longer history, find the
longest beginning that is known, summarise only the rest, and combine the two.

## Baseline implementation

[baseline.py](baseline.py) summarises the whole history each time.

## Optimized implementation

[optimized.py](optimized.py):

1. One walk over the items makes a digest of each beginning. Lengths are hashed too, so items
   cannot run into each other.
2. The longest beginning with a remembered summary is used. If an item in it was changed, its
   digest is another one, and a shorter beginning is used, or none.
3. The rest is summarised and combined, and the result is remembered under the digest of the
   whole.
4. `prepare(items, executor)` does the same in the background, for example right after an answer
   was sent, so that the next request finds the work done. It copies the list first.

**The contract.** For every cut of a sequence into `a` and `b`: `combine(summarise(a),
summarise(b)) == summarise(a + b)`. `combine` must not change its arguments. `check(items)` tests
this for all cuts of an example; call it in a test of your own.

## Usage

```python
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from velopt.caching import PrefixSummary


def count_words(messages):
    return Counter(word for message in messages for word in message.split())


words = PrefixSummary(count_words, lambda a, b: a + b, encode=str.encode)
words.check(["a b", "b", "c a"])  # does the contract hold?

history = ["hello there", "hello again"]
assert words.of(history)["hello"] == 2
history.append("and hello once more")
assert words.of(history)["hello"] == 3  # only the new message was counted

with ThreadPoolExecutor(1) as executor:
    history.append("goodbye")
    words.prepare(history, executor).result()
```

## Benchmark

```bash
velopt bench caching.rolling_prefix --quick
```

Word counts of a conversation are asked for after each message. All counts must be equal; time and
the number of messages processed (`messages_processed`) are compared.

## Time complexity

Per call O(n) for the digests of n items, plus summarising the new ones, plus one `combine`. The
baseline summarises n items.

## Space complexity

At most `max_prefixes` summaries.

## Trade-offs

- All items are still hashed at each call. If summarising is as cheap as hashing, nothing is
  gained.
- If `combine` is expensive, for example because it copies a large dictionary, it can eat up the
  gain for short histories.
- If the caller can guarantee that a history only grows, a running value next to it is simpler
  than any cache.
- An edit near the beginning costs a full run.

## Limitations

- A summary that breaks the contract gives wrong results without an error, for instance an average
  of averages, or "the first five" combined carelessly. A text written by a language model does
  not keep it either: combining shortens, so the result depends on where the cuts were.
- `encode` must cover everything of an item that the summary looks at.
- Summaries are shared: do not change a returned one.
- An empty history is given to `summarise` directly and not remembered.
- Exceptions of the three functions reach the caller, or the future of `prepare`, and nothing is
  stored. `ValueError` if `max_prefixes` is below 1.
- Thread-safe. A request that comes while `prepare` is still at work does the same work itself.

## Tests

`tests/caching/rolling_prefix` compares with full summaries on random histories that grow, shrink,
branch and are edited, counts the processed items, and covers the contract check with good and bad
reducers, the copy made by `prepare`, failures, eviction and threads.
