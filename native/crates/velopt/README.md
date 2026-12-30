# velopt

Optimization techniques as plain functions for Rust. The Python package of the same name uses the
same code through its optional extension; this crate knows nothing about Python.

| Module | What it does | Instead of |
|---|---|---|
| `serialization` | checks a whole JSON document and returns where one member's value is | building the whole document |
| `vectors` | JSON vectors to fixed-decimal text in one pass; dot products in batches | parsing, normalising and writing in separate passes |
| `numbers` | fixed decimals, rounded half to even on the exact value; checks lists of numbers | one `format!` for each number; one test for each byte |
| `text` | finds many known words in one pass | one search for each word |
| `imaging` | writes a PNG from raw pixels | an image object and trial filters |
| `containment` | turns a panic into "no answer" | a panic that crosses a border |

## Use it

Read one member of a large document:

```rust
use velopt::serialization::find_member;

let answer = br#"{"items": [[0.25, 0.5], [1.5, 2.0]], "usage": {"units": 14}}"#;
let span = find_member(answer, "usage").unwrap().unwrap();
assert_eq!(&answer[span], br#"{"units": 14}"#);
```

Turn numbered vectors into text:

```rust
use velopt::vectors::{TextOptions, vectors_to_text};

let answer = br#"{"items": [{"index": 1, "vector": [0, 2]}, {"index": 0, "vector": [3, 4]}]}"#;
let options = TextOptions { normalize: true, decimals: 2, ..TextOptions::default() };
assert_eq!(vectors_to_text(answer, &options).unwrap(), ["[0.60,0.80]", "[0.00,1.00]"]);
```

Write numbers and a picture:

```rust
use velopt::imaging::{Image, Pixel, PngOptions, encode_png};
use velopt::numbers::join_fixed;

assert_eq!(join_fixed(&[0.125, 0.375], 2, " ").unwrap(), "0.12 0.38");

let image = Image { pixels: &[0, 85, 170, 255], width: 2, height: 2, pixel: Pixel::Grey, stride: None };
let file = encode_png(&image, &PngOptions::default()).unwrap();
assert!(file.starts_with(b"\x89PNG"));
```

## What to expect

- **Errors are types.** Every function returns an `enum` or `struct` that implements `Error`. No
  function panics on any input.
- **An error is not always a verdict.** The JSON functions also refuse valid but unusual documents:
  more than 200 levels of nesting, integers of more than 640 digits. Use a general parser for those.
- **No `unsafe`** in this crate or in `velopt-core`. The deflate that `imaging` uses is written in
  Rust, but not without `unsafe`.
- **Memory.** Like most Rust code, these functions end the process if the system has no memory left.
- **Sums run from left to right**, each step rounded to a double, so results are the same on every
  machine and equal to the same loop in another language. That rules out some faster orders.

## Examples and measurements

```bash
cargo run --release --example read_member
cargo run --release --example vectors_to_text
cargo run --release --example write_png -- picture.png
cargo run --release --example compare
```

`compare` checks that both ways give the same result, then times them on your machine.

## License

MIT
