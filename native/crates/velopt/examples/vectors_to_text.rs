//! Turns a JSON answer with numbered vectors into one text for each vector.

use std::num::NonZeroUsize;

use velopt::vectors::{TextOptions, VectorError, vectors_to_text};

fn main() -> Result<(), VectorError> {
    let answer = br#"{
        "items": [
            {"index": 1, "vector": [0.5, 0.5, 0.5, 0.5]},
            {"index": 0, "vector": [3.0, 4.0, 0.0, 12.0]}
        ],
        "usage": {"units": 2}
    }"#;
    for (title, options) in [
        ("as they are", TextOptions::default()),
        (
            "two components, normalised",
            TextOptions {
                dims: NonZeroUsize::new(2),
                normalize: true,
                decimals: 4,
            },
        ),
    ] {
        println!("{title}:");
        for (index, text) in vectors_to_text(answer, &options)?.iter().enumerate() {
            println!("  {index}: {text}");
        }
    }
    let gap = br#"{"items": [{"index": 1, "vector": [1.0]}]}"#;
    if let Err(error) = vectors_to_text(gap, &TextOptions::default()) {
        println!("an answer with a gap: {error}");
    }
    Ok(())
}
