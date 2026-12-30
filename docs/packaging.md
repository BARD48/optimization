# Packaging

Velopt has not been published to a package index. Install it from a checkout or from files you built
yourself.

## One distribution, two kinds of wheel

| | Pure wheel | Native wheel |
|---|---|---|
| Made by | `python -m build` | `VELOPT_BUILD_NATIVE=1 python -m build` |
| File name ends in | `py3-none-any.whl` | `cp311-abi3-<platform>.whl` |
| Runs on | every platform | that platform, CPython 3.11 or later |
| Needs Rust to build | no | yes |
| Needs Rust to install | no | no |

Both hold the same Python code. The native wheel adds `velopt._native`; without it the same functions
run in Python and give the same results. The source distribution carries the Rust sources, and
installing from it builds the pure package unless `VELOPT_BUILD_NATIVE=1` is set. A failed native
build is an error: it does not silently turn into a pure wheel.

The extension contains code of the Rust projects it depends on. Their notices are in
[native/THIRD_PARTY_LICENSES.txt](../native/THIRD_PARTY_LICENSES.txt), and a native wheel carries them
as `velopt/_native_licenses.txt`. After a change of `native/Cargo.lock`, write that file again with
`python scripts/native_licenses.py`.

Free-threaded builds of CPython cannot load the stable ABI; they use the pure wheel.

## Settings of the build

| Variable | Effect |
|---|---|
| `VELOPT_BUILD_NATIVE=1` | compile and include the extension |
| `CARGO` | the cargo to use instead of the one on the path |
| `CARGO_TARGET_DIR` | where cargo keeps its files |
| `VELOPT_PLATFORM_TAG` | a stricter wheel tag, for example the manylinux tag of a build container |

A Linux wheel gets the plain `linux_x86_64` tag, which is right for the machine it was built on. For
a wheel that others install, build in a manylinux container, set the tag, and verify it with
`auditwheel show`.

## Verifying

```bash
python scripts/check_package.py --extras all        # pure wheel and sdist
python scripts/check_package.py --native --tests    # with the extension, and its tests
```

The script builds both archives, looks inside them, installs each into an empty environment, leaves
the checkout and uses the package there: version, list, info, check, a benchmark and `copy`.

## Extras

| Extra | Installs | For |
|---|---|---|
| none | nothing | everything that does not name a requirement in the [catalog](../CATALOG.md) |
| `imaging` | Pillow | comparing and decoding images |
| `documents` | pypdfium2, Pillow | PDF pages |
| `vectors` | NumPy | the comparison with an array library |
| `database` | psycopg, psycopg-pool | PostgreSQL techniques |
| `all` | all of these | |
