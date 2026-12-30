# velopt-core

The algorithms behind [Velopt](https://github.com/BARD48/optimization), without any Python. Most
programs should depend on the `velopt` crate, which re-exports these modules:

| Module | What it does |
|---|---|
| `serialization` | checks a whole JSON document and says where one member's value is |
| `vectors` | JSON vectors to fixed-decimal text in one pass, batched dot products |
| `numbers` | fixed decimals, rounded half to even on the exact binary value; lists of numbers checked without converting them, long runs of digits eight at a time |
| `text` | finds many known words in ASCII text |
| `imaging` | writes a PNG from raw 8 bit pixels |
| `containment` | turns a panic into "no answer" |

The crate forbids `unsafe` code, returns typed errors, and does not panic on any input. Its only
direct dependency is `flate2`, with a deflate written in Rust.
