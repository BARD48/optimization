//! Reads the small count at the end of an answer full of numbers.

use velopt::serialization::{ScanError, find_member};

fn main() -> Result<(), ScanError> {
    let numbers: Vec<String> = (0..10_000)
        .map(|n| format!("{}", f64::from(n) / 7.0))
        .collect();
    let answer = format!(
        r#"{{"items": [{}], "note": "\"usage\": 1", "usage": {{"units": 14}}}}"#,
        numbers.join(", ")
    );
    match find_member(answer.as_bytes(), "usage")? {
        Some(span) => println!(
            "usage, found at byte {}: {}",
            span.start,
            &answer[span.clone()]
        ),
        None => println!("the answer has no usage"),
    }
    let cut = &answer.as_bytes()[..answer.len() - 1];
    match find_member(cut, "usage") {
        Ok(_) => println!("the last byte is not missed"),
        Err(error) => println!("without the last byte: {error}"),
    }
    Ok(())
}
