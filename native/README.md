# The Rust part of Velopt

Three crates in one workspace:

| Crate | What it is |
|---|---|
| [`velopt-core`](crates/velopt-core) | the algorithms, without Python and without `unsafe` |
| [`velopt`](crates/velopt) | the crate Rust programs use: it re-exports the modules, with examples |
| [`velopt-python`](crates/velopt-python) | the optional Python extension `velopt._native`; not published by itself |

The Python package works without any of this. With the extension, the techniques of
`velopt.native` give the same results and the same exceptions, and do some of the work here.

## The rule for the extension: decline, never guess

A native function answers only what it is certain about. For anything else it returns `None`: a
damaged or unusual document, a buffer of another format, a limit that is reached. The Python code
then works on the **original** input and gives the answer, or raises the usual exception. So:

- errors always come from Python and look the same with and without the extension;
- a document is never read twice from its source, because the fallback uses the same bytes;
- a limit in Rust (200 levels of nesting, integers of 640 digits) is not a limit for the user.

## What can go wrong

- **A panic is contained.** It ends the one call, which counts as declined, and Python answers. The
  panic's message still goes to standard error.
- **A crash is not.** An abort, a stack overflow, a memory fault or running out of memory inside
  native code ends the whole process, and no `try` in Python can catch it. The code is written to
  avoid them: the scanners do not recurse, the core forbids `unsafe`, and sizes are checked before
  memory is taken. The binding needs `unsafe` in one place, to read a Python buffer without
  copying it; the conditions are written next to it.
- **A native call cannot be interrupted.** Ctrl+C takes effect when it returns.

## The interpreter lock

| Input | What happens |
|---|---|
| `bytes`, `str`, a view of `bytes` | read in place, lock released |
| a writable buffer, long work (PNG, joined text) | copied once, lock released |
| a writable buffer, short work (sums, dot products) | read in place, lock kept |

## Build

You need Rust 1.85 or later.

```bash
cd native
cargo test --workspace
cargo run --release --example compare
```

The Python wheel with the extension, from the root of the repository:

```bash
VELOPT_BUILD_NATIVE=1 python -m build --wheel
```

The wheel uses Python's stable ABI, so one build serves Python 3.11 and later on that platform.

To try the extension in a checkout, build it and put it next to the package under the name Python
looks for:

```bash
cargo build --release --locked -p velopt-python --manifest-path native/Cargo.toml
cp native/target/release/libvelopt_native.so src/velopt/_native.abi3.so
```

On macOS the library is called `libvelopt_native.dylib` and is copied to the same name; on Windows
it is `velopt_native.dll` and is copied to `_native.pyd`.

## Dependencies

The core uses `flate2` with `zlib-rs`, a deflate written in Rust, so no C compiler is needed. The
binding uses `pyo3`. Everything else is the standard library.
