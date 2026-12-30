# Fetch cheaply first, fully only when needed

`io.cheap_then_full`

## Problem

Some pages show their content only after their scripts have run, so a browser is used. Then it is
used for all pages, although a plain request would bring the same text for most of them.

## When to use it

- There are two ways to the same content, and one costs far more than the other: a request and a
  browser, a parser and a model, a text layer and character recognition.
- A quick test can tell whether the cheap result is good enough.

## Approach

Try the cheap way, test the result, and take the expensive way only if the test fails. Remember
for each site which way helped.

## Baseline implementation

[baseline.py](baseline.py) uses the full fetcher for everything.

## Optimized implementation

[optimized.py](optimized.py), `EscalatingFetcher`:

1. Calls `cheap` and asks `is_complete`. An exception from `cheap` counts as a failed test.
2. Calls `full` after a failure and returns what it brings, marked with `complete`.
3. Counts for each site how often in a row `cheap` failed where `full` succeeded. At
   `after_failures` the site goes straight to `full`.
4. Forgets that after `remember` seconds, because sites change, and after a success of `cheap`.
   The number of sites remembered is limited; the oldest goes first.
5. Does not blame `cheap` for a page that `full` cannot complete either.

## Usage

```python
from velopt.io import EscalatingFetcher

pages = {"https://a.example/": "<p>all here</p>", "https://b.example/": "<script></script>"}
fetcher = EscalatingFetcher(
    cheap=lambda url: pages[url],
    full=lambda url: "<p>made by a script</p>",
    is_complete=lambda url, content: "<p>" in content,
)
for url in pages:
    print(fetcher.fetch(url))
```

| Argument | Meaning |
|---|---|
| `cheap`, `full` | functions of the address that return the content |
| `is_complete` | `is_complete(url, content)` says whether it will do |
| `after_failures` | failures in a row that send a site straight to `full` |
| `remember` | seconds until `cheap` is tried there again |
| `max_sites` | sites remembered |
| `site` | function that groups addresses; by default host and port |

## Benchmark

```bash
velopt bench io.cheap_then_full --quick
```

The text of pages in memory is extracted with a search or with a full parser that also unpacks
script data. The texts must be equal; the calls of the full extractor are reported.

## Time complexity

One cheap call and one test per address, plus a full call for those that need it. A site that
always needs `full` pays for the cheap attempt only `after_failures` times per `remember` seconds.

## Space complexity

One small record for each remembered site, at most `max_sites`.

## Trade-offs

- Where most pages need `full`, the cheap attempts are lost time.
- When the two cost about the same, use the better one always.
- A site with pages of both kinds may be sent to `full` as a whole for a while. Group by a part
  of the path with `site=` if that is common.

## Limitations

- **Everything depends on the test.** A page that looks complete and is not is accepted: test for
  something that only the real content has, not only for a length.
- A temporary failure of `cheap` counts like a permanent one. Two of them send the site to `full`
  until the time is up.
- Exceptions of `full` are passed on. `ValueError` for wrong numbers.
- Safe for threads if your functions are. They are plain functions: in async code run `fetch` in
  a thread.
- What is learned is kept in memory and lost with the process.

## Tests

`tests/io/cheap_then_full` covers both ways, exceptions, learning, forgetting by time and by
success, the limit of sites, pages that nobody can complete, threads, and equality with the
baseline.
