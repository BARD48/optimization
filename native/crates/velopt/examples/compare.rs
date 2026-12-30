//! Times each function against the plain way of doing the same, with the standard library only.
//!
//! `cargo run --release --example compare`. Both ways must give the same result before anything is
//! timed, and they take turns, so that a change in the machine's speed meets both.

use std::error::Error;
use std::fmt::Write;
use std::hint::black_box;
use std::num::NonZeroUsize;
use std::time::{Duration, Instant};

use velopt::imaging::{Image, Pixel, PngOptions, RowFilter, encode_png};
use velopt::numbers::{count_numbers, count_numbers_by, digit_run_bytewise, join_fixed};
use velopt::serialization::find_member;
use velopt::text::WordScanner;
use velopt::vectors::{
    TextOptions, dot_many, dot_many_threads, normalize, parse_vectors, vectors_to_text,
};

const ROUNDS: usize = 9;

fn once<T>(work: impl Fn() -> T) -> Duration {
    let start = Instant::now();
    black_box(work());
    start.elapsed()
}

fn median(mut times: Vec<Duration>) -> Duration {
    times.sort();
    times[times.len() / 2]
}

/// Prints one line: the plain way, the other way, and how their medians compare.
fn compare<T: PartialEq>(title: &str, plain: impl Fn() -> T, other: impl Fn() -> T) {
    assert!(plain() == other(), "{title}: the two ways differ");
    let (mut first, mut second) = (Vec::new(), Vec::new());
    for round in 0..ROUNDS {
        if round % 2 == 0 {
            first.push(once(&plain));
            second.push(once(&other));
        } else {
            second.push(once(&other));
            first.push(once(&plain));
        }
    }
    let (first, second) = (median(first), median(second));
    let ratio = second.as_secs_f64() / first.as_secs_f64().max(1e-12);
    println!("{title:<46} {first:>12.3?} {second:>12.3?} {ratio:>8.2}x");
}

/// Numbers that look like measurements, the same on every run.
fn numbers(count: usize) -> Vec<f64> {
    let mut state = 1_u64;
    (0..count)
        .map(|_| {
            state = state
                .wrapping_mul(6_364_136_223_846_793_005)
                .wrapping_add(1);
            (state >> 11) as f64 / (1_u64 << 53) as f64 - 0.5
        })
        .collect()
}

fn answer(vectors: usize, dims: usize) -> String {
    let values = numbers(vectors * dims);
    let items: Vec<String> = values
        .chunks(dims)
        .enumerate()
        .map(|(index, vector)| format!(r#"{{"index": {index}, "vector": {vector:?}}}"#))
        .collect();
    format!(
        r#"{{"items": [{}], "usage": {{"units": 7}}}}"#,
        items.join(", ")
    )
}

fn main() -> Result<(), Box<dyn Error>> {
    println!(
        "{:<46} {:>12} {:>12} {:>9}",
        "", "plain way", "this crate", "ratio"
    );

    let document = answer(64, 1024);
    let bytes = document.as_bytes();
    compare(
        "one member: all numbers converted | scan only",
        || {
            let vectors = parse_vectors(bytes).map(|vectors| vectors.len());
            vectors.is_ok_and(|count| count == 64)
        },
        || find_member(bytes, "usage").is_ok_and(|span| span.is_some()),
    );

    let options = TextOptions {
        normalize: true,
        ..TextOptions::default()
    };
    compare(
        "vectors to text: step by step | one pass",
        || {
            let mut vectors = parse_vectors(bytes).unwrap_or_default();
            vectors.iter_mut().for_each(|vector| {
                normalize(vector);
            });
            let texts = vectors.iter().map(|vector| {
                let parts: Vec<String> = vector.iter().map(|v| format!("{v:.6}")).collect();
                format!("[{}]", parts.join(","))
            });
            texts.collect::<Vec<_>>()
        },
        || vectors_to_text(bytes, &options).unwrap_or_default(),
    );

    let values = numbers(100_000);
    compare(
        "fixed decimals: write! | join_fixed",
        || {
            let mut out = String::new();
            for (at, value) in values.iter().enumerate() {
                // Writing to a String cannot fail.
                let _ = write!(out, "{}{value:.6}", if at > 0 { "," } else { "" });
            }
            out
        },
        || join_fixed(&values, 6, ",").unwrap_or_default(),
    );

    let listed: Vec<String> = values.iter().map(|value| value.to_string()).collect();
    let listed = listed.join(",");
    compare(
        "a list of numbers checked: by bytes | by bytes, then by eight",
        || count_numbers_by(listed.as_bytes(), b',', digit_run_bytewise).unwrap_or(0),
        || count_numbers(listed.as_bytes(), b',').unwrap_or(0),
    );

    let words: Vec<String> = (0..200).map(|n| format!("word{n}")).collect();
    let text: String = (0..20_000)
        .map(|n| format!("some word{} here. ", n % 400))
        .collect();
    let scanner = WordScanner::new(&words, false)?;
    compare(
        "200 words: one search each | one pass",
        || {
            let mut count = 0;
            for word in &words {
                let inside = |at: Option<char>| at.is_some_and(|c| c.is_alphanumeric() || c == '_');
                count += text
                    .match_indices(word.as_str())
                    .filter(|(at, _)| !inside(text[..*at].chars().next_back()))
                    .filter(|(at, _)| !inside(text[at + word.len()..].chars().next()))
                    .count();
            }
            count
        },
        || scanner.find(&text).map_or(0, |found| found.len()),
    );

    let (matrix, query) = (numbers(4000 * 512), numbers(512));
    let threads = std::thread::available_parallelism()
        .map_or(1, NonZeroUsize::get)
        .min(4);
    let threads = NonZeroUsize::new(threads).unwrap_or(NonZeroUsize::MIN);
    compare(
        "4000 dot products: one thread | up to four",
        || dot_many(&matrix, &query).unwrap_or_default(),
        || dot_many_threads(&matrix, &query, threads).unwrap_or_default(),
    );

    let (width, height) = (1240, 1754);
    let pixels: Vec<u8> = (0..width * height)
        .map(|at| {
            if at / width % 20 < 8 && at * 7 % 13 < 6 {
                0
            } else {
                255
            }
        })
        .collect();
    let size = |row_filter, level| {
        let image = Image {
            pixels: &pixels,
            width: width as u32,
            height: height as u32,
            pixel: Pixel::Grey,
            stride: None,
        };
        let options = PngOptions {
            level,
            row_filter,
            ..PngOptions::default()
        };
        encode_png(&image, &options).is_ok()
    };
    compare(
        "a page as PNG: level 6, up | level 1, no filter",
        || size(RowFilter::Up, 6),
        || size(RowFilter::None, 1),
    );
    Ok(())
}
