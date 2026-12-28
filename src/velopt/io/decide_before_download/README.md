# Decide before the download

`io.decide_before_download`

## Problem

A program follows many links and wants only some of the files: certain types, up to a size. It
downloads everything and throws most of it away.

## When to use it

- Few of the linked files are wanted, and the unwanted ones are large.
- The list, the names or the headers say something about type or size.

## Approach

Refuse early, accept late. Name, declared type and declared size may rule a file out before the
download. They never rule it in: the content is checked after the download as before.

## Baseline implementation

[baseline.py](baseline.py) fetches every candidate and applies the final check.

## Optimized implementation

[optimized.py](optimized.py), `Selector`:

1. `refuses` looks at what the list says. A declared size above the limit is a no. For the type,
   the name and the declared type must **both** speak against the file, or one of them when the
   other is silent. `application/octet-stream` counts as silence.
2. If the type or the size is still unknown and `head` is given, one `HEAD` request asks for them
   and the same rule is applied again. A `HEAD` that fails proves nothing.
3. Everything still in doubt is downloaded.
4. `accepts` checks what really came: its size, and its content or type.

## Usage

```python
from velopt.io import Candidate, Selector

files = {"https://example.org/a.pdf": b"%PDF-1.7 ...", "https://example.org/b.png": b"..."}
selector = Selector(
    ["application/pdf"], max_bytes=10_000_000, check=lambda body: body.startswith(b"%PDF-")
)
found = selector.select(map(Candidate, files), get=lambda url: (None, files[url]))
print([candidate.url for candidate, body in found])
print("downloaded:", selector.downloaded, "skipped:", selector.skipped)
```

| Argument | Meaning |
|---|---|
| `types` | wanted media types; `image/*` stands for a family |
| `max_bytes` | largest file accepted |
| `check` | looks at the content; without it the declared type or the name decides |
| `get(url)` | returns `(declared type, body)` |
| `head(url)` | returns `(declared type, size)`; optional |

## Benchmark

```bash
velopt bench io.decide_before_download --quick
```

Links to files of several types and sizes on a local server, with gaps and lies in what is
declared. Both variants must accept the same files; bytes and requests are reported.

## Time complexity

O(number of candidates) decisions, at most one `HEAD` for each, and the downloads that remain.

## Space complexity

One file at a time.

## Trade-offs

- `HEAD` costs a round trip. For small files that is as much as the download: leave `head` out.
- When most files are wanted, the decisions save nothing.
- For a file of unknown size, a download with a hard limit (`io.bounded_download`) avoids the
  extra question.

## Limitations

- **A wrong "no" is final.** A wanted file that is listed as too large, or whose name and type
  both say something else, is never fetched. A wrong "yes" only costs a download.
- Types are guessed from names with Python's own table. Names with two endings, such as `.tar.gz`,
  unknown endings and endings of programs on a server, such as `.php`, count as silent.
- Without `check`, a file whose type is unknown to the end is not accepted.
- Errors of `get` are passed on and end the iteration; any `Exception` of `head` is a doubt.
  `ValueError` for empty types or a negative limit.
- `select` is a plain generator for one thread; it fetches while you iterate.

## Tests

`tests/io/decide_before_download` covers each source of a decision and their disagreement, `HEAD`
that is missing, fails or lies, files that are not what they say, and the same accepted files as
the baseline for random lists.
