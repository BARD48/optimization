# Velopt

A modular Python and Rust toolkit for high-performance computing, memory efficiency, data processing
and reusable system optimization.

Each technique is a small module that solves one performance problem. It comes with the usual way to
compare against, tests, a runnable example and a benchmark that checks the results before it
measures. Use the package, or copy the single file you need into your project.

- Python 3.11 or later, no required dependencies.
- Optional Rust extension. Without it the same functions run in Python and give the same results.
- MIT licensed.

## Start in a minute

Velopt is not on a package index yet. Install it from a checkout:

```bash
git clone https://github.com/BARD48/optimization
cd optimization
python -m venv .venv
. .venv/bin/activate              # Windows: .venv\Scripts\activate
python -m pip install .
```

Then look something up, see it work and measure it on your machine:

```bash
velopt list --search memory
velopt demo caching.single_flight
velopt bench caching.single_flight --quick
```

`python -m velopt ...` does the same where scripts are not on the path.

```python
import asyncio

from velopt.caching import SingleFlight

calls = 0


async def load_report(name: str) -> str:
    global calls
    calls += 1
    await asyncio.sleep(0.01)  # a slow query
    return f"report {name}"


async def main() -> None:
    flight = SingleFlight()
    answers = await asyncio.gather(
        *(flight.do("march", lambda: load_report("march")) for _ in range(20))
    )
    print(len(answers), "answers from", calls, "query")


asyncio.run(main())
```

## Which problem do you have?

A selection. All techniques, with when to use them and when not to, are in [CATALOG.md](CATALOG.md).

| Problem | Technique | Try it | The price |
|---|---|---|---|
| The same slow request arrives many times at once | [caching.single_flight](src/velopt/caching/single_flight/README.md) | `velopt demo caching.single_flight` | a failure reaches everyone who waited |
| Results are computed again and again | [caching.ttl_cache](src/velopt/caching/ttl_cache/README.md) | `velopt demo caching.ttl_cache` | answers may be as old as the time limit |
| A few large entries fill the cache | [caching.weighted_cache](src/velopt/caching/weighted_cache/README.md) | `velopt demo caching.weighted_cache` | sizes must be known or estimated |
| A rebuilt snapshot doubles memory for a moment | [caching.release_before_rebuild](src/velopt/caching/release_before_rebuild/README.md) | `velopt demo caching.release_before_rebuild` | readers wait during the rebuild |
| Large temporary buffers come and go | [memory.buffer_pool](src/velopt/memory/buffer_pool/README.md) | `velopt demo memory.buffer_pool` | idle buffers stay allocated |
| Data does not fit in memory, or only sometimes | [memory.spill_to_disk](src/velopt/memory/spill_to_disk/README.md) | `velopt demo memory.spill_to_disk` | slower once it is on disk |
| Start-up loads what one run never uses | [memory.lazy_import](src/velopt/memory/lazy_import/README.md) | `velopt demo memory.lazy_import` | the first use pays, and may fail late |
| Every lookup scans a list | [indexing.hash_index](src/velopt/indexing/hash_index/README.md) | `velopt demo indexing.hash_index` | the index takes memory and must follow changes |
| Unchanged files are processed again | [indexing.skip_unchanged](src/velopt/indexing/skip_unchanged/README.md) | `velopt demo indexing.skip_unchanged` | a manifest must be kept |
| A small field sits in a very large JSON body | [serialization.extract_field](src/velopt/serialization/extract_field/README.md) | `velopt demo serialization.extract_field` | little to gain on small bodies |
| Vectors are parsed, normalised and printed step by step | [vectors.fused_pipeline](src/velopt/vectors/fused_pipeline/README.md) | `velopt demo vectors.fused_pipeline` | less flexible than separate steps |
| The same, and a compiler is available | [native.fused_vectors](src/velopt/native/fused_vectors/README.md) | `velopt demo native.fused_vectors` | a platform wheel to build |
| Pixels become PNG files through an image object | [imaging.direct_png](src/velopt/imaging/direct_png/README.md) | `velopt demo imaging.direct_png` | larger files for photographs |
| A PDF is held in memory page after page | [documents.page_window](src/velopt/documents/page_window/README.md) | `velopt demo documents.page_window` | pages come in order |
| Too many jobs run or wait at once | [concurrency.bounded_executor](src/velopt/concurrency/bounded_executor/README.md) | `velopt demo concurrency.bounded_executor` | submitters wait |
| One lock covers slow work | [concurrency.narrow_lock](src/velopt/concurrency/narrow_lock/README.md) | `velopt demo concurrency.narrow_lock` | work may be done twice |
| Heavy work freezes the event loop | [concurrency.off_loop](src/velopt/concurrency/off_loop/README.md) | `velopt demo concurrency.off_loop` | a hand-over for each call |
| Connections are held while waiting for something else | [database.short_hold](src/velopt/database/short_hold/README.md) | `velopt demo database.short_hold` | more, shorter transactions |
| A lock's connection breaks and work goes on unprotected | [database.fenced_write](src/velopt/database/fenced_write/README.md) | `velopt demo database.fenced_write` | every write checks its token |
| Rows are inserted one by one | [database.batch_insert](src/velopt/database/batch_insert/README.md) | `velopt demo database.batch_insert` | one bad row affects its batch |
| Large jobs together exhaust memory | [reliability.memory_admission](src/velopt/reliability/memory_admission/README.md) | `velopt demo reliability.memory_admission` | needs an estimate of each job |
| Work is lost or repeated after a restart | [reliability.leased_jobs](src/velopt/reliability/leased_jobs/README.md) | `velopt demo reliability.leased_jobs` | a write for each claim |
| Shutdown hangs on telemetry | [reliability.bounded_telemetry](src/velopt/reliability/bounded_telemetry/README.md) | `velopt demo reliability.bounded_telemetry` | the oldest records may be dropped |
| Files are read whole to be copied | [io.chunked_copy](src/velopt/io/chunked_copy/README.md) | `velopt demo io.chunked_copy` | more calls for small files |
| Every request opens a connection | [io.client_reuse](src/velopt/io/client_reuse/README.md) | `velopt demo io.client_reuse` | idle connections must be retired |
| Unchanged pages are downloaded again | [io.conditional_fetch](src/velopt/io/conditional_fetch/README.md) | `velopt demo io.conditional_fetch` | the server must send validators |
| A comparison of two versions is unfair or noisy | [measurement.mirrored_order](src/velopt/measurement/mirrored_order/README.md) | `velopt demo measurement.mirrored_order` | takes longer than one run each |
| Requests stall and nobody knows why | [measurement.loop_lag](src/velopt/measurement/loop_lag/README.md) | `velopt demo measurement.loop_lag` | a small constant cost |

Run any of them with `velopt demo <id>`, read about it with `velopt info <id>`, and check the
trade-off on your own data before you adopt it: most of these cost something where the problem does
not exist.

## Commands

| Command | Does |
|---|---|
| `velopt list [--domain D] [--search WORD] [--experiments]` | find a technique |
| `velopt info <id>` | its documentation |
| `velopt demo <id>` | run its example |
| `velopt bench <id> [--quick] [--isolate] [--output FILE]` | compare the results, then measure |
| `velopt bench --all --quick` | the same for everything that needs no server |
| `velopt copy <id> <folder>` | copy its one file into your project |
| `velopt check` | check catalog, documents and examples against the code |

## Optional parts

```bash
python -m pip install ".[imaging]"      # Pillow
python -m pip install ".[documents]"    # PDF pages: pypdfium2, Pillow
python -m pip install ".[vectors]"      # NumPy, only for a comparison
python -m pip install ".[database]"     # PostgreSQL: psycopg, psycopg-pool
python -m pip install ".[all]"
VELOPT_BUILD_NATIVE=1 python -m pip install .   # with the Rust extension; needs cargo
```

The Rust code can be used on its own: see [docs/native-extension.md](docs/native-extension.md).

## Whole programs

| Example | Puts together |
|---|---|
| [examples/page_export.py](examples/page_export.py) | pages rendered by a bounded pool, encoded without copies, streamed into a zip |
| [examples/cached_client.py](examples/cached_client.py) | a client that reuses connections, joins equal requests and reads one field of large answers |
| [examples/vector_import.py](examples/vector_import.py) | vectors parsed in one pass, stored in batches, unchanged items skipped on the next run |

They run offline: `python examples/page_export.py`.

## How far to trust it

- A benchmark first compares the results of all variants with the usual way and measures only if they
  agree. Mostly that means equal. Where the usual way loses or mixes up results, the suite says what
  has to agree and counts the rest. How it works, and what the figures cannot tell you:
  [docs/benchmarking.md](docs/benchmarking.md).
- Many techniques are not about time: they save memory, calls or connections, or keep a result
  correct under load. Their benchmarks say so and show the count that matters.
- Ideas that work but did not earn a recommendation are kept in [experiments](experiments), with
  their tests and what came out.
- One complete run is stored with its conditions, also where a technique gained nothing:
  [benchmarks/results](benchmarks/results/README.md). The figures belong to that machine.
- PostgreSQL techniques are tested against a real server, the others without any service.
- Version 0.1.0: names and signatures may still change.

## More

[Catalog](CATALOG.md) · [Benchmarking](docs/benchmarking.md) ·
[Native extension](docs/native-extension.md) · [Packaging](docs/packaging.md) ·
[Contributing](CONTRIBUTING.md) · [License](LICENSE)
