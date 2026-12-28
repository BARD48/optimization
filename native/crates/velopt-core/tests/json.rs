//! The JSON functions on generated documents: every span is known, and all damage is noticed.

mod common;

use common::Random;
use velopt_core::serialization::find_member;
use velopt_core::vectors::{TextOptions, vectors_to_text};

const NAMES: [&str; 6] = [
    "usage",
    r"\u0075sage",
    "items",
    "",
    r#"\"usage\""#,
    "usag\u{e9}",
];
const SCALARS: [&str; 12] = [
    "0",
    "-0.5e-3",
    "12345678901234567890",
    "true",
    "false",
    "null",
    "NaN",
    r#""""#,
    r#""\"usage\":1""#,
    r#""{[,:]}""#,
    r#""\u00e9\n\\""#,
    "\"\u{1F600} \u{11f}\"",
];
/// What the noise is made of: the bytes that mean something in JSON, and one letter of two bytes.
const NOISE: &[u8] = b"{}[]\",:\\u0019eE+-. tfnNI\xC3\xA9";
const SPACES: [&str; 5] = ["", "", " ", "\n", "\t \r\n"];

fn value(random: &mut Random, depth: usize, out: &mut String) {
    let kind = random.below(if depth == 0 { 1 } else { 3 });
    if kind == 0 {
        out.push_str(random.pick(&SCALARS));
        return;
    }
    out.push(if kind == 1 { '[' } else { '{' });
    let count = random.below(4);
    for at in 0..count {
        if at > 0 {
            out.push(',');
        }
        out.push_str(random.pick(&SPACES));
        if kind == 2 {
            out.push_str(&format!("\"{}\"", random.pick(&NAMES)));
            out.push_str(random.pick(&SPACES));
            out.push(':');
            out.push_str(random.pick(&SPACES));
        }
        value(random, depth - 1, out);
        out.push_str(random.pick(&SPACES));
    }
    out.push(if kind == 1 { ']' } else { '}' });
}

/// A document, and the text of the last member that is called `usage`, however that is written.
fn document(random: &mut Random) -> (String, Option<String>) {
    let mut out = String::from(random.pick(&SPACES));
    out.push('{');
    let mut wanted = None;
    for at in 0..random.below(6) {
        if at > 0 {
            out.push(',');
        }
        out.push_str(random.pick(&SPACES));
        let name = random.pick(&NAMES);
        out.push_str(&format!(
            "\"{name}\"{}:{}",
            random.pick(&SPACES),
            random.pick(&SPACES)
        ));
        let start = out.len();
        value(random, 4, &mut out);
        if name == NAMES[0] || name == NAMES[1] {
            wanted = Some(out[start..].to_owned());
        }
        out.push_str(random.pick(&SPACES));
    }
    out.push('}');
    (out, wanted)
}

#[test]
fn the_span_is_right_on_generated_documents() {
    let mut random = Random::new(1);
    let mut present = 0;
    for _ in 0..3000 {
        let (document, wanted) = document(&mut random);
        let span = find_member(document.as_bytes(), "usage").expect(&document);
        assert_eq!(
            span.map(|span| &document[span]),
            wanted.as_deref(),
            "{document}"
        );
        present += usize::from(wanted.is_some());
    }
    assert!(
        (500..2900).contains(&present),
        "both cases occur: {present}"
    );
}

#[test]
fn no_prefix_of_a_document_is_a_document() {
    let mut random = Random::new(2);
    for _ in 0..100 {
        let (document, _) = document(&mut random);
        for length in 0..document.len() {
            assert!(
                find_member(&document.as_bytes()[..length], "usage").is_err(),
                "{document}"
            );
        }
        let longer = format!(
            "{document}{}",
            random.pick(&["{}", "x", ",", "}", "0", "\0"])
        );
        assert!(find_member(longer.as_bytes(), "usage").is_err(), "{longer}");
    }
}

#[test]
fn any_bytes_are_answered_without_a_panic() {
    let mut random = Random::new(3);
    let options = TextOptions::default();
    let answer =
        br#"{"items":[{"index":1,"vector":[1,-2.5e0]},{"index":0,"vector":[0,3]}],"n":{}}"#;
    assert!(vectors_to_text(answer, &options).is_ok());
    for at in 0..answer.len() {
        for byte in 0..=255 {
            let mut changed = answer.to_vec();
            changed[at] = byte;
            // Whatever the answer is: a refusal, or two vectors.
            if let Ok(texts) = vectors_to_text(&changed, &options) {
                assert_eq!(texts.len(), 2);
            }
            let _ = find_member(&changed, "n");
        }
    }
    for _ in 0..20_000 {
        let noise: Vec<u8> = (0..random.below(40))
            .map(|_| NOISE[random.below(NOISE.len())])
            .collect();
        let _ = find_member(&noise, "a");
        let _ = vectors_to_text(&noise, &options);
    }
}
