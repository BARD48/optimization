# Fetch each content once, not each address

`io.duplicate_addresses`

## Problem

A site shows the same page at many addresses: with a fragment, with parameters in another order,
with parameters that only say where a visitor came from. A reader of the site that takes each
address for a page fetches and stores the same content again and again.

## When to use it

- You collect pages by following links or from lists of addresses.
- Many addresses on the site carry tracking, session or display parameters.

## Approach

Bring every address to one form first. Then learn from what was fetched: if pages stay the same
whatever a parameter says, stop fetching addresses that differ only in it. Keep testing the rule.

## Baseline implementation

[baseline.py](baseline.py) fetches every address that is written differently.

## Optimized implementation

[optimized.py](optimized.py):

1. `canonical` lowers the host, drops the default port and the fragment and sorts the parameters.
2. `PatternWatch` groups addresses by shape: parts of the path with a digit count as equal, so that
   `/item/1` and `/item/2` are learned together.
3. When two addresses of one path had the same content, the parameters in which they differ get a
   vote. Votes count once per content: a thousand empty result pages prove nothing.
4. After `sample` votes it checks all addresses seen for this shape. If a single pair with
   different contents would fall together, these parameters are never left out.
5. From then on `known` answers addresses that differ only in a parameter left out. Every
   `recheck_every`-th time it answers `None`, so that one is fetched and the rule tested.
6. If the test fails, `learn` forgets the shape, asks for twice the votes from now on, and returns
   the addresses it had answered from the wrong rule.

`fetch_distinct` puts this together for a list of addresses.

## Usage

```python
from velopt.io import PatternWatch, fetch_distinct

fetched = []


def fetch(url):  # stands for your client; this site ignores "ref"
    fetched.append(url)
    return url.partition("?")[0].encode()


urls = [f"http://a.example/item/{n}?ref={ref}" for n in range(20) for ref in ("x", "y", "z")]
watch = PatternWatch()
contents = fetch_distinct(urls, fetch, watch)
print(len(contents), "contents,", len(fetched), "fetches")
print(watch.idle_parameters(urls[0]))
```

With a loop of your own, ask `watch.known(url)` before each fetch and call
`watch.learn(url, content)` after it. Fetch what comes back in `doubtful`.

Pages often contain a clock, a token or their own address. Take such things out of what you pass
to `learn`, or no two contents are ever equal.

## Benchmark

```bash
velopt bench io.duplicate_addresses --quick
```

A local server has items and lists, each with a parameter that matters, and links with and without
two tracking parameters. The content found for every single address is compared.

## Time complexity

O(size of the content) per fetch for its digest, O(length of the address) otherwise. Deciding on a
group of parameters takes one pass over the addresses of the shape, once per group.

## Space complexity

O(`max_patterns` · `max_records`): an address and a digest each, no contents. `fetch_distinct`
returns the contents, equal ones only once.

## Trade-offs

- A smaller `sample` saves more fetches and errs more often. A parameter that matters on few pages
  only may be left out until a test meets one of them.
- A smaller `recheck_every` finds errors sooner and costs more fetches.
- If you know the site, a fixed list of parameters to drop is simpler and works from the start.

## Limitations

- Paths with words that differ per page, such as `/news/a-long-title`, are a shape each. They need
  other pages of the same shape before anything is learned.
- A page that changed between two fetches looks like a parameter that matters. That costs fetches,
  never contents. Use a new watch for each run over a site.
- Sorted parameters, `?a` equal to `?a=` and `+` equal to `%20` go slightly beyond the standard.
  Paths stay as they are, including their percent signs.
- For addresses with user data, remember that contents may depend on cookies and headers too: use
  one watch per identity.
- `canonical` raises `ValueError` for addresses that `urllib.parse.urlsplit` refuses.
- One thread or one event loop at a time. Nothing in the watch blocks or awaits.
- A source's own statement that one address is a copy of another is a hint: confirm it by comparing
  the content. When the address that was kept disappears, let a surviving copy take over instead of
  dropping the content with it.

## Tests

`tests/io/duplicate_addresses` covers the common form and what must stay apart, single and joint
parameters, absent ones, empty pages, a parameter that matters on one page before and after the
rule was made, the addresses taken back, the bounds, and equality with fetching everything.
