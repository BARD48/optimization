# The compiled extension

Velopt works without Rust. The extension `velopt._native` makes some operations cheaper; it never
adds a function or changes an answer.

## The rule: decline, never guess

A native function answers only when it is certain. For everything unusual, such as damaged input, an
encoding it does not read, or a number outside its limits, it returns "declined", and the Python path
runs on the same, original input. Two things follow:

- Results, exceptions and messages are the same with and without the extension.
- The input is read once. Falling back never repeats a request, a write or a count.

A panic inside Rust is caught at the border and counts as "declined". A crash of the process, such as
a memory fault, a stack overflow or an abort, is a different matter: no Python code can catch it. The
core crate therefore forbids `unsafe` code and does not recurse over its input.

## Is it installed?

```bash
velopt check          # the last line says whether the extension is present
```

```python
from velopt.native import native_available

print("compiled" if native_available() else "pure Python")
```

## Building it

Install [Rust](https://rustup.rs), then:

```bash
VELOPT_BUILD_NATIVE=1 python -m pip install .
```

In PowerShell: `$env:VELOPT_BUILD_NATIVE = "1"; python -m pip install .`

An editable install (`pip install -e .`) stays pure. To work on the Rust code and test it from
Python, compile it into the checkout, where git ignores it:

```bash
python -m pip install hatchling
python scripts/build_native.py            # again after every change in Rust
python -m pytest tests/native
python scripts/build_native.py --remove   # back to pure Python
```

## The Rust workspace

| Crate | Use |
|---|---|
| `velopt-core` | the algorithms; no Python, no `unsafe` |
| `velopt` | the public crate: `velopt::imaging`, `velopt::vectors`, `velopt::serialization` |
| `velopt-python` | the binding, built as `velopt._native`; not meant to be published |

None of them is on crates.io. In another Rust project, use the crate by path or from git:

```toml
[dependencies]
velopt = { git = "https://github.com/BARD48/optimization" }
```

```bash
cd native
cargo test --workspace --exclude velopt-python
cargo run --release -p velopt --example compare
```

`velopt-python` is left out of `cargo test` because an extension module is linked by the Python that
loads it. Its tests are the Python tests in `tests/native`, which run with the extension and without.

## What to expect from it

Crossing the border between the languages has a price for every call and for every Python object that
is converted. The extension pays when one call does much work on bytes or buffers. It does not pay for
many small calls, or when the result is a large structure of Python objects. The techniques
`native.coarse_call` and `native.buffer_input`, and the experiment `native.per_step_calls`, show both
sides.
