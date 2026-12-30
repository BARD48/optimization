//! Reading one member of a large JSON object without building the rest.

use std::ops::Range;

pub use crate::json::{MAX_DEPTH, MAX_INTEGER_DIGITS, ScanError};

use crate::json::Scanner;

/// Checks the whole document and returns the bytes of the last top-level member called `name`.
///
/// - `Ok(Some(span))`: `document[span]` is the member's value, a complete JSON value.
/// - `Ok(None)`: the document is an object without such a member.
/// - `Err(..)`: see [`ScanError`]. Damage anywhere in the document is an error, also after the
///   member. Valid but unusual documents (nesting, very long integers) are refused as well.
///
/// Names are compared with their escapes resolved. A member of a nested object, or text inside a
/// string, is never taken for the wanted one. Memory use does not grow with the document.
///
/// ```
/// use velopt_core::serialization::find_member;
///
/// let document = br#"{"items": [{"usage": 1}, "\"usage\": 2"], "usage": {"units": 7}}"#;
/// let span = find_member(document, "usage")?.expect("the member is there");
/// assert_eq!(&document[span], br#"{"units": 7}"#);
/// assert_eq!(find_member(document, "units")?, None);
/// assert!(find_member(&document[..document.len() - 1], "usage").is_err());
/// # Ok::<(), velopt_core::serialization::ScanError>(())
/// ```
pub fn find_member(document: &[u8], name: &str) -> Result<Option<Range<usize>>, ScanError> {
    let mut scanner = Scanner::new(document)?;
    scanner.space();
    if scanner.peek() != Some(b'{') {
        return Err(ScanError::NotAnObject);
    }
    let mut found = None;
    scanner.members(|scanner, member| -> Result<(), ScanError> {
        let wanted = member.is(name)?;
        let start = scanner.position();
        scanner.value(1)?;
        if wanted {
            found = Some(start..scanner.position());
        }
        Ok(())
    })?;
    scanner.end()?;
    Ok(found)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn member<'a>(document: &'a str, name: &str) -> Result<Option<&'a str>, ScanError> {
        Ok(find_member(document.as_bytes(), name)?.map(|span| &document[span]))
    }

    #[test]
    fn the_span_is_the_value_and_nothing_around_it() {
        let document =
            "\n{ \"a\" : 1.50 , \"b\":[ 1, {\"a\": 2} ],\"c\"\t:\"x\\\"a\\\":3\", \"d\":{ } }\n";
        assert_eq!(member(document, "a"), Ok(Some("1.50")));
        assert_eq!(member(document, "b"), Ok(Some("[ 1, {\"a\": 2} ]")));
        assert_eq!(member(document, "c"), Ok(Some("\"x\\\"a\\\":3\"")));
        assert_eq!(member(document, "d"), Ok(Some("{ }")));
        assert_eq!(member(document, "e"), Ok(None));
        assert_eq!(member("{}", "a"), Ok(None));
    }

    #[test]
    fn the_last_of_repeated_names_counts_however_it_is_written() {
        assert_eq!(member(r#"{"a":1,"\u0061":2,"b":3}"#, "a"), Ok(Some("2")));
        assert_eq!(member(r#"{"":0,"a":1}"#, ""), Ok(Some("0")));
        assert_eq!(member("{\"\u{e7}a\":4}", "\u{e7}a"), Ok(Some("4")));
    }

    #[test]
    fn damage_after_the_member_is_still_an_error() {
        for document in [
            r#"{"a":1,"b":}"#,
            r#"{"a":1} x"#,
            r#"{"a":1"#,
            r#"{"a":1,}"#,
        ] {
            assert!(member(document, "a").is_err(), "{document}");
        }
        for document in ["", "[]", "1", "null", " "] {
            assert_eq!(
                member(document, "a"),
                Err(ScanError::NotAnObject),
                "{document}"
            );
        }
    }

    #[test]
    fn the_outer_object_counts_as_a_level() {
        let nested = |n: usize| format!("{{\"a\":{}{}}}", "[".repeat(n), "]".repeat(n));
        assert!(member(&nested(MAX_DEPTH - 1), "a").is_ok());
        assert_eq!(member(&nested(MAX_DEPTH), "a"), Err(ScanError::TooDeep));
    }
}
