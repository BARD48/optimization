//! The algorithms behind Velopt, without any Python.
//!
//! Every function either answers with certainty or returns a typed error that says why it does
//! not. An error is not always a verdict on the input: the JSON functions also refuse valid but
//! unusual documents (very deep nesting, very long integers), so that a caller with a second,
//! more general parser can use that one instead.

#![forbid(unsafe_code)]

pub mod containment;
pub mod imaging;
mod json;
pub mod numbers;
pub mod serialization;
pub mod text;
pub mod vectors;

/// The version of this crate, shared by the whole workspace.
pub const VERSION: &str = env!("CARGO_PKG_VERSION");

/// Bytes this crate has written itself, as text. They are always UTF-8, so nothing is replaced.
fn into_text(bytes: Vec<u8>) -> String {
    String::from_utf8(bytes)
        .unwrap_or_else(|error| String::from_utf8_lossy(error.as_bytes()).into_owned())
}
