# Comparable runs

`measurement.comparable_runs`

## Problem

Two result files are called `search-...json`, one from last week and one from today, and today's figures
are better. But today's data set was cut, or the cache was on, or a library was updated along with the
change that is being praised. The files do not say, and nobody remembers.

## When to use it

- Figures are stored and compared later, or by somebody else.
- A script computes ratios between runs and should stop when they do not belong together.
- Results are published, so the description of the machine must not tell whose it is.

## Approach

Store with the figures what they are figures of. Compare these descriptions first. Refuse to go on if
anything differs that was not named beforehand as the thing under test.

## Baseline implementation

[baseline.py](baseline.py) takes files with the same kind of name for runs of the same kind.

## Optimized implementation

[optimized.py](optimized.py):

1. `RunManifest` holds a digest of the data, the settings, the versions and the class of the machine:
   system, architecture and number of processors.
2. `digest_data` goes over the contents, not the name, and marks where each part ends.
3. Paths, addresses, and the name of this host or user are refused when the manifest is made, so that they
   cannot get into a published file.
4. `compare_manifests` lists every difference. Those named in `allow` are listed apart.
5. A field that one run lacks makes the runs not comparable, allowed or not: its value could have been
   anything. So does a manifest without data, settings, versions or machine.
6. `1`, `1.0`, `True` and `"1"` are different settings.

## Usage

```python
from velopt.measurement import RunManifest, compare_manifests, digest_data

rows = [b"first row", b"second row"]
before = RunManifest(
    data=digest_data(rows),
    settings={"workers": 4, "cache": False},
    versions={"library": "2.1"},
)
after = RunManifest(
    data=digest_data(rows),
    settings={"workers": 4, "cache": True},
    versions={"library": "2.2"},
)
stored = before.to_json()  # next to the figures

result = compare_manifests(stored, after, allow=["versions.library"])
print(result.comparable, result.reasons, result.allowed)

compare_manifests(stored, after, allow=["versions.library", "settings.cache"]).require()
```

`require()` raises `NotComparable` with all reasons. Files are read in blocks:
`digest_data(iter(lambda: file.read(1 << 20), b""))`; use the same size of blocks each time.

## Benchmark

```bash
velopt bench measurement.comparable_runs --quick
```

Pairs of runs whose names look alike differ in their data, a setting, a version or the machine, or in
nothing. `wrongly_compared` counts different ones that were accepted.

## Time complexity

O(bytes of data) once for the digest, then O(fields) for each comparison.

## Space complexity

O(fields).

## Trade-offs

- You must write the settings down. A setting that is not in the manifest is not compared; the best source
  is the object from which the run itself takes them.
- Equal manifests do not mean equal conditions: a busy machine is not visible here. See
  [run_gate](../run_gate/README.md).
- Being strict costs repeated runs. Allowing a difference by name is one word, and it is then written in
  the result.

## Limitations

- Recognising private text is a safety net, not a proof. It sees paths, addresses, and this machine's own
  names of three letters or more, not the names of customers.
- A setting that happens to be called like the user of the machine is refused; rename it.
- Two different machines of the same class count as the same.
- `ValueError` for values that are not text, finite numbers or booleans, for a `data` that is no digest, for
  an unknown name in `allow`, and for text that is not a manifest. `NotComparable` is a `ValueError` too.
- Manifests are plain values and safe to share between threads. Do not change the mappings afterwards.

## Tests

`tests/measurement/comparable_runs` changes each field alone, removes each one, checks allowed and misspelt
names, equality after storing, borders between parts of the data, and that no path, host or user gets in.
