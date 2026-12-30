//! The public names are where the documentation says, and their errors are ordinary errors.

use std::error::Error;

use velopt::{imaging, numbers, serialization, text, vectors};

fn refusals() -> Vec<Box<dyn Error + Send + Sync>> {
    let image = imaging::Image {
        pixels: &[],
        width: 1,
        height: 1,
        pixel: imaging::Pixel::Rgba,
        stride: None,
    };
    vec![
        Box::new(serialization::find_member(b"[]", "a").unwrap_err()),
        Box::new(vectors::vectors_to_text(b"{", &vectors::TextOptions::default()).unwrap_err()),
        Box::new(vectors::dot_many(&[1.0], &[]).unwrap_err()),
        Box::new(numbers::join_fixed(&[f64::NAN], 1, ",").unwrap_err()),
        Box::new(numbers::count_numbers(b"1,", b',').unwrap_err()),
        Box::new(numbers::count_numbers(b"1", b'.').unwrap_err()),
        Box::new(text::WordScanner::new(&[""], false).unwrap_err()),
        Box::new(imaging::encode_png(&image, &imaging::PngOptions::default()).unwrap_err()),
    ]
}

#[test]
fn every_error_says_something() {
    let messages: Vec<String> = refusals().iter().map(ToString::to_string).collect();
    assert_eq!(
        messages,
        [
            "the document is not an object",
            "not valid JSON at byte 1",
            "1 numbers are not rows of 0",
            "the number at index 0 is not finite",
            "the entry at byte 2 is not a number",
            "a number may hold the separator",
            "word 0 is not one ASCII word",
            "expected 4 to 4 bytes, got 0",
        ]
    );
    assert_eq!(velopt::VERSION, env!("CARGO_PKG_VERSION"));
    assert_eq!(velopt::containment::contained(|| Some(1)), Some(1));
}
