# Download only what changed

`io.conditional_fetch`

## Problem

A page, a feed or a file is fetched every hour, and most of the time it is the same as before. All
its bytes travel again, and whatever comes after the download is done again too.

## When to use it

- The same addresses are visited more than once.
- The content is large compared with a request, or processing it is expensive.

## Approach

HTTP has a question for this. The client sends back the `ETag` or `Last-Modified` it received, and
the server answers `304 Not Modified` without a body when they still hold.

## Baseline implementation

[baseline.py](baseline.py) downloads every time and compares a digest with the last one.

## Optimized implementation

[optimized.py](optimized.py), `ConditionalFetcher`:

1. Remembers for each address the digest and the validators, and keeps the content.
2. Sends `If-None-Match` and `If-Modified-Since` when it has them.
3. On `304` returns the stored content. If that is gone, or the answer names another `ETag` than
   the one stored, it asks once more without a condition.
4. Without validators the content travels, and `changed` still tells from the digest whether it is
   new.
5. Weak tags (`W/"..."`) are sent as they came and compared without their prefix.
6. Content marked `Cache-Control: no-store` is returned but not kept.

It brings no HTTP client of its own: `send` is a function around the one you use.

## Usage

```python
from velopt.bench.servers import LocalServer, Reply, ask  # stand in for a server and a client
from velopt.io import ConditionalFetcher


def page(request):
    if request.headers.get("If-None-Match") == '"v1"':
        return Reply(status=304)
    return Reply(b"a long page", headers={"ETag": '"v1"'})


with LocalServer(page) as server:
    fetcher = ConditionalFetcher(lambda url, headers: ask(url, headers=headers))
    print(fetcher.fetch(server.url("/")))
    print(fetcher.fetch(server.url("/")))
```

| Argument | Meaning |
|---|---|
| `send` | `send(url, headers)` makes one GET; returns `status`, `headers` and `body` |
| `bodies` | mapping for the contents; a dictionary by default |
| `max_entries` | addresses remembered |

## Benchmark

```bash
velopt bench io.conditional_fetch --quick
```

Pages with a tag, with a date and with neither are visited in several rounds while some change.
Contents and `changed` must be equal for every visit; the bytes the server sent are reported.

## Time complexity

One request per visit, two when the stored content was lost. An unchanged page costs O(1) bytes
instead of O(size).

## Space complexity

The contents of up to `max_entries` addresses. Pass a mapping on disk when that is too much.

## Trade-offs

- For pages that change at every visit, and for tiny ones, it saves nothing and keeps the content
  in memory.
- Pages with a date, a counter or a token in them get a new tag each time. Ask for a stable
  address, or compare the extracted text instead.
- If the raw bytes are kept and each result records the version of the processor that made it, "not
  modified" can lead to processing again after an upgrade, without a download. Without the raw bytes
  the validators of such an address must be dropped, or the new processor never sees the content.

## Limitations

- A server can be wrong: a `304` for changed content, or a date with the step of a second. Fetch
  without condition now and then if that matters.
- The address alone is the key. If the answer depends on other headers (`Vary`: language, login),
  use one fetcher for each combination.
- Freshness rules (`max-age`, `Expires`) are not applied: every call asks the server.
- `FetchError` for any status besides 200 and a usable 304; what was stored stays. Errors of
  `send` are passed on. `ValueError` for `max_entries` below 1.
- Safe for threads if `send` and `bodies` are. Two threads that fetch the same address at the same
  time both ask. `send` is a plain function: in async code run `fetch` in a thread.

## Tests

`tests/io/conditional_fetch` covers tags, weak tags, dates and pages without either against a real
local server, lost content, a `304` that nobody asked for or that names another tag, the limit of
entries, other statuses, `no-store`, and equality with the baseline over random changes.
