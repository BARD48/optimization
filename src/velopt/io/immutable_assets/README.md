# Immutable assets

`io.immutable_assets`

## Problem

A page needs scripts, style sheets, fonts and pictures. Their names stay the same from release to
release, so the browser cannot know whether its copy is still right. It asks about each of them at
every page load, and each question costs a round trip, although the answer is nearly always "not
modified". With a fixed lifetime instead, visitors see a mix of old and new files after a release.

## When to use it

- You publish static files together with the pages that refer to them.
- Visitors come back, or open more than one page.

## Approach

Put a digest of the content into the name. Such a name can never stand for other content, so the
browser may keep the file for a year without asking. A new release brings new names, and the pages
refer to them. Only the entry documents are checked at each visit.

## Baseline implementation

[baseline.py](baseline.py) copies the files under their own names and lets the browser ask before
each use.

## Optimized implementation

[optimized.py](optimized.py), `fingerprint_tree`:

1. Files that match `entries` keep their names. All others get 16 hexadecimal digits of the
   SHA-256 of their content before the suffix.
2. References in HTML, SVG, CSS, JavaScript and web manifests are rewritten. The digest is taken
   *after* that, so a changed picture also renames the style sheet that shows it, and so on up to
   the entry. Files that refer to each other in a circle cannot have such names and are refused.
3. A reference that does not lead to a file of the tree stays as it is.
4. Files are written first, entry documents last, each in one step. A page never refers to a file
   that is not there yet.
5. Names of earlier releases stay for a grace period, for pages that are still open in a browser. A
   small manifest in the target folder records them. Files that it does not list are never deleted.

`cache_headers(path)` gives the header that fits the name.

## Usage

```python
from pathlib import Path

from velopt.io import cache_headers, fingerprint_tree

Path("site").mkdir()
Path("site/index.html").write_text('<script src="app.js"></script>')
Path("site/app.js").write_text("console.log('hello')")

build = fingerprint_tree("site", "public")
print(Path("public/index.html").read_text())
for name in build.names.values():
    print(name, cache_headers(name))
```

| Argument | Meaning |
|---|---|
| `entries` | patterns of names that must stay: pages, `favicon.ico`, `robots.txt` |
| `base` | the address at which `target` is served, for references that start with `/` |
| `grace` | seconds for which replaced names stay in place |
| `clock` | the current time in seconds, for tests |

## Benchmark

```bash
velopt bench io.immutable_assets --quick
```

A small browser with a cache visits a page several times, and a picture changes half way. What the
visitor sees must be the same at each visit; the requests and the bytes sent are reported.

## Time complexity

The build reads each file once and looks for references in text files: O(total size). A repeated
visit costs one request per entry document instead of one per file.

## Space complexity

The build holds the files of the tree in memory. On disk, the target also keeps the files that were
replaced within the grace period.

## Trade-offs

- The first visit gains nothing.
- A small change in a file that everything refers to renames everything that depends on it.
- If you use a bundler, it does this already. This module is for sites without one.
- Without returning visitors there is only the extra build step.

## Limitations

- Names put together at run time (`"img/" + name`) cannot be found. The same goes for absolute
  addresses with a host, attributes other than `src`, `srcset`, `href`, `poster` and `data`, paths in
  scripts without a leading `./`, `../` or `/`, and `<base href>`. Look at `unreferenced` in the
  result, and keep such files in `entries`.
- Modules that import each other in a circle are refused, although browsers allow them.
- `cache_headers` looks at the name alone. Use it only for files written by `fingerprint_tree`;
  another file with such a name would be cached for a year.
- Pages older than the grace period lose their files. Choose it longer than people keep a page open.
- `AssetError` (a `ValueError`) for circles, an entry that looks like a renamed file, a broken
  manifest, and a name that exists with other content. These are found before anything is written.
  An `OSError` on the way leaves the old pages working; run the build again.
- One build at a time for one target. The function blocks: call it from a thread in async code.

## Tests

`tests/io/immutable_assets` covers each kind of reference and what must stay untouched, changes
that pass through several files, circles, equal results on every run, the grace period, foreign
files, a failed write, and the requests of a browser with a cache.
