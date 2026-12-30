//! Vectors: from a JSON answer to text in one pass, and dot products in batches.
//!
//! Sums run from left to right and every step is rounded to a double: no fused multiply-add, no
//! reordering. The same loop in another language therefore gives the same bits.

use std::error::Error;
use std::fmt;
use std::num::NonZeroUsize;
use std::sync::{Mutex, PoisonError};

use crate::into_text;
use crate::json::{ScanError, Scanner};
use crate::numbers::{MAX_DECIMALS, push_fixed};

/// What [`vectors_to_text`] does to each vector on its way.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TextOptions {
    /// Keep only this many components. `None` keeps all.
    pub dims: Option<NonZeroUsize>,
    /// Divide each vector by its Euclidean length, after the cut.
    pub normalize: bool,
    /// Digits after the point, at most [`MAX_DECIMALS`].
    pub decimals: usize,
}

impl Default for TextOptions {
    /// All components, not normalised, six decimals.
    fn default() -> Self {
        Self {
            dims: None,
            normalize: false,
            decimals: 6,
        }
    }
}

/// Why vectors were not read or written. `item` is the place in the list, not the `index`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[non_exhaustive]
pub enum VectorError {
    /// The document as a whole was refused.
    Document(ScanError),
    /// The object has no member `items`.
    NoItems,
    /// `items`, `index` or `vector` stands twice in one object.
    RepeatedMember,
    /// An item without `index` or without `vector`.
    IncompleteItem {
        /// Its place.
        item: usize,
    },
    /// An `index` that is not a plain whole number, is repeated, or is not below the item count.
    WrongIndex {
        /// Its place.
        item: usize,
    },
    /// An empty vector, one of another length than the first, or one shorter than `dims`.
    WrongLength {
        /// Its place.
        item: usize,
    },
    /// A component, or the vector's length, is too large for a finite double.
    NotFinite {
        /// Its place.
        item: usize,
    },
    /// More than [`MAX_DECIMALS`] decimals were asked for.
    TooManyDecimals {
        /// What was asked for.
        decimals: usize,
    },
}

impl fmt::Display for VectorError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Document(error) => fmt::Display::fmt(error, f),
            Self::NoItems => write!(f, "the document has no list of items"),
            Self::RepeatedMember => write!(f, "a member stands twice in one object"),
            Self::IncompleteItem { item } => write!(f, "item {item} lacks its index or its vector"),
            Self::WrongIndex { item } => write!(f, "the index of item {item} is wrong or repeated"),
            Self::WrongLength { item } => write!(f, "the vector of item {item} has a wrong length"),
            Self::NotFinite { item } => write!(f, "the vector of item {item} is too large"),
            Self::TooManyDecimals { decimals } => {
                write!(f, "{decimals} decimals are more than {MAX_DECIMALS}")
            }
        }
    }
}

impl Error for VectorError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        match self {
            Self::Document(error) => Some(error),
            _ => None,
        }
    }
}

impl From<ScanError> for VectorError {
    fn from(error: ScanError) -> Self {
        Self::Document(error)
    }
}

/// Reads the vectors one by one and keeps, in index order, what `finish` makes of each.
struct Reader<F> {
    dims: Option<NonZeroUsize>,
    finish: F,
    kept: Vec<f64>,
    length: usize,
}

impl<T, F: FnMut(&mut Vec<f64>) -> Option<T>> Reader<F> {
    fn new(dims: Option<NonZeroUsize>, finish: F) -> Self {
        Self {
            dims,
            finish,
            kept: Vec::new(),
            length: 0,
        }
    }

    fn read(&mut self, document: &[u8]) -> Result<Vec<T>, VectorError> {
        let mut scanner = Scanner::new(document)?.without_constants();
        scanner.space();
        if scanner.peek() != Some(b'{') {
            return Err(ScanError::NotAnObject.into());
        }
        let mut items = None;
        scanner.members(|scanner, name| -> Result<(), VectorError> {
            if name.is("items")? {
                if items.is_some() {
                    return Err(VectorError::RepeatedMember);
                }
                items = Some(self.items(scanner)?);
            } else {
                scanner.value(1)?;
            }
            Ok(())
        })?;
        scanner.end()?;
        in_order(items.ok_or(VectorError::NoItems)?)
    }

    fn items(&mut self, scanner: &mut Scanner<'_>) -> Result<Vec<(u64, T)>, VectorError> {
        let mut found = Vec::new();
        scanner.elements(|scanner| -> Result<(), VectorError> {
            let item = found.len();
            let (mut index, mut vector) = (None, None);
            scanner.members(|scanner, name| -> Result<(), VectorError> {
                let repeated = if name.is("index")? {
                    let number = scanner.number()?;
                    let value = number.as_index().ok_or(VectorError::WrongIndex { item })?;
                    index.replace(value).is_some()
                } else if name.is("vector")? {
                    vector.replace(self.vector(scanner, item)?).is_some()
                } else {
                    scanner.value(3)?;
                    false
                };
                if repeated {
                    return Err(VectorError::RepeatedMember);
                }
                Ok(())
            })?;
            match (index, vector) {
                (Some(index), Some(vector)) => found.push((index, vector)),
                _ => return Err(VectorError::IncompleteItem { item }),
            }
            Ok(())
        })?;
        Ok(found)
    }

    fn vector(&mut self, scanner: &mut Scanner<'_>, item: usize) -> Result<T, VectorError> {
        let keep = self.dims.map_or(usize::MAX, NonZeroUsize::get);
        let kept = &mut self.kept;
        kept.clear();
        let mut length = 0;
        scanner.elements(|scanner| -> Result<(), VectorError> {
            let number = scanner.number()?;
            if length < keep {
                let value = number.nearest();
                if !value.is_finite() {
                    return Err(VectorError::NotFinite { item });
                }
                kept.push(value);
            }
            length += 1;
            Ok(())
        })?;
        if item == 0 {
            self.length = length;
        }
        if length == 0 || length != self.length || self.dims.is_some_and(|dims| length < dims.get())
        {
            return Err(VectorError::WrongLength { item });
        }
        (self.finish)(&mut self.kept).ok_or(VectorError::NotFinite { item })
    }
}

/// Puts each value at its index. With as many places as values, no repeat means none is missing.
fn in_order<T>(items: Vec<(u64, T)>) -> Result<Vec<T>, VectorError> {
    let mut places: Vec<Option<T>> = Vec::new();
    places.resize_with(items.len(), || None);
    for (item, (index, value)) in items.into_iter().enumerate() {
        match places.get_mut(usize::try_from(index).unwrap_or(usize::MAX)) {
            Some(place) if place.is_none() => *place = Some(value),
            _ => return Err(VectorError::WrongIndex { item }),
        }
    }
    Ok(places.into_iter().flatten().collect())
}

/// Reads `{"items": [{"index": i, "vector": [...]}, ...]}` and returns the vectors in index order.
///
/// The rules for the document are those of [`vectors_to_text`].
///
/// ```
/// use velopt_core::vectors::parse_vectors;
///
/// let answer = br#"{"items": [{"index": 1, "vector": [2]}, {"index": 0, "vector": [1.5]}]}"#;
/// assert_eq!(parse_vectors(answer)?, [[1.5], [2.0]]);
/// # Ok::<(), velopt_core::vectors::VectorError>(())
/// ```
pub fn parse_vectors(document: &[u8]) -> Result<Vec<Vec<f64>>, VectorError> {
    Reader::new(None, |kept: &mut Vec<f64>| Some(std::mem::take(kept))).read(document)
}

/// Reads numbered vectors from a JSON answer and returns the text of each, in index order.
///
/// The document is an object whose member `items` is a list of objects with an `index` and a
/// `vector`. Other members may stand anywhere. Each vector is cut to `dims`, divided by its length
/// if `normalize` is set (a vector of length zero stays as it is), and written as `[v,v,...]` with
/// fixed decimals. The indexes must be `0 .. n - 1` in any order, and all vectors equally long.
///
/// Numbers are read as the nearest double; the integer `-0` is `0.0`. Components cut off by `dims`
/// must be numbers, but their size is not looked at. The whole document is checked: `NaN`,
/// `Infinity` or damage anywhere is an error. So is a repeated `items`, `index` or `vector`.
///
/// ```
/// use velopt_core::vectors::{TextOptions, vectors_to_text};
///
/// let answer = br#"{"items": [{"index": 1, "vector": [0, 2]}, {"index": 0, "vector": [3, 4]}]}"#;
/// let options = TextOptions { normalize: true, decimals: 3, ..TextOptions::default() };
/// assert_eq!(vectors_to_text(answer, &options)?, ["[0.600,0.800]", "[0.000,1.000]"]);
/// # Ok::<(), velopt_core::vectors::VectorError>(())
/// ```
pub fn vectors_to_text(document: &[u8], options: &TextOptions) -> Result<Vec<String>, VectorError> {
    let decimals = options.decimals;
    if decimals > MAX_DECIMALS {
        return Err(VectorError::TooManyDecimals { decimals });
    }
    Reader::new(options.dims, |kept: &mut Vec<f64>| {
        if options.normalize && !normalize(kept) {
            return None;
        }
        Some(vector_text(kept, decimals))
    })
    .read(document)
}

/// `[v,v,...]`. The values are finite and the decimals checked.
fn vector_text(values: &[f64], decimals: usize) -> String {
    let mut out = Vec::with_capacity(values.len().saturating_mul(decimals + 4).min(1 << 24));
    out.push(b'[');
    for (at, &value) in values.iter().enumerate() {
        if at > 0 {
            out.push(b',');
        }
        push_fixed(&mut out, value, decimals);
    }
    out.push(b']');
    into_text(out)
}

/// Adds up the squares from left to right, starting at zero.
///
/// ```
/// assert_eq!(velopt_core::vectors::sum_of_squares(&[3.0, 4.0]), 25.0);
/// assert_eq!(velopt_core::vectors::sum_of_squares(&[]), 0.0);
/// ```
pub fn sum_of_squares(values: &[f64]) -> f64 {
    values
        .iter()
        .fold(0.0, |total, value| total + value * value)
}

/// Divides the vector by its Euclidean length, in place.
///
/// A vector of length zero stays as it is. Returns `false`, and changes nothing, when the length is
/// not a finite number.
///
/// ```
/// let mut vector = [3.0, 4.0];
/// assert!(velopt_core::vectors::normalize(&mut vector));
/// assert_eq!(vector, [0.6, 0.8]);
/// ```
pub fn normalize(vector: &mut [f64]) -> bool {
    let norm = sum_of_squares(vector).sqrt();
    if !norm.is_finite() {
        return false;
    }
    if norm > 0.0 {
        for value in vector {
            *value /= norm;
        }
    }
    true
}

/// The matrix is not a whole number of rows as long as the query, or the query is empty.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ShapeError {
    /// Numbers in the matrix.
    pub matrix: usize,
    /// Numbers in the query, which is the length of a row.
    pub query: usize,
}

impl fmt::Display for ShapeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} numbers are not rows of {}", self.matrix, self.query)
    }
}

impl Error for ShapeError {}

fn dot(row: &[f64], query: &[f64]) -> f64 {
    row.iter()
        .zip(query)
        .fold(0.0, |total, (a, b)| total + a * b)
}

fn check_shape(matrix: &[f64], query: &[f64]) -> Result<(), ShapeError> {
    if query.is_empty() || matrix.len() % query.len() != 0 {
        return Err(ShapeError {
            matrix: matrix.len(),
            query: query.len(),
        });
    }
    Ok(())
}

/// The dot product of the query with each row of a matrix whose rows stand one after the other.
///
/// ```
/// use velopt_core::vectors::dot_many;
///
/// assert_eq!(dot_many(&[1.0, 2.0, 3.0, 4.0], &[10.0, 1.0])?, [12.0, 34.0]);
/// assert!(dot_many(&[1.0, 2.0, 3.0], &[10.0, 1.0]).is_err());
/// # Ok::<(), velopt_core::vectors::ShapeError>(())
/// ```
pub fn dot_many(matrix: &[f64], query: &[f64]) -> Result<Vec<f64>, ShapeError> {
    check_shape(matrix, query)?;
    Ok(matrix
        .chunks_exact(query.len())
        .map(|row| dot(row, query))
        .collect())
}

/// [`dot_many`] with up to `threads` threads, the calling one included. The answer is the same.
///
/// The threads live only as long as the call. If the system gives fewer than asked for, the others
/// do all the work.
pub fn dot_many_threads(
    matrix: &[f64],
    query: &[f64],
    threads: NonZeroUsize,
) -> Result<Vec<f64>, ShapeError> {
    check_shape(matrix, query)?;
    let rows = matrix.len() / query.len();
    let threads = threads.get().min(rows);
    if threads <= 1 {
        return dot_many(matrix, query);
    }
    let mut answers = vec![0.0; rows];
    share_out(matrix, query, &mut answers, threads);
    Ok(answers)
}

/// Computes one answer for each row with `threads` threads, the calling one included.
fn share_out(matrix: &[f64], query: &[f64], answers: &mut [f64], threads: usize) {
    let part = answers.len().div_ceil(threads);
    let rows = matrix.chunks(part * query.len());
    let parts = Mutex::new(rows.zip(answers.chunks_mut(part)));
    let work = || {
        loop {
            // The lock is held only while a part is taken, not while it is worked on.
            let next = parts.lock().unwrap_or_else(PoisonError::into_inner).next();
            let Some((rows, answers)) = next else { break };
            for (row, answer) in rows.chunks_exact(query.len()).zip(answers) {
                *answer = dot(row, query);
            }
        }
    };
    std::thread::scope(|scope| {
        for _ in 1..threads {
            if std::thread::Builder::new()
                .spawn_scoped(scope, work)
                .is_err()
            {
                break;
            }
        }
        work();
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    fn text(document: &str, options: TextOptions) -> Result<Vec<String>, VectorError> {
        vectors_to_text(document.as_bytes(), &options)
    }

    fn plain(document: &str) -> Result<Vec<String>, VectorError> {
        text(
            document,
            TextOptions {
                decimals: 1,
                ..TextOptions::default()
            },
        )
    }

    fn cut(dims: usize) -> TextOptions {
        TextOptions {
            dims: NonZeroUsize::new(dims),
            decimals: 1,
            ..TextOptions::default()
        }
    }

    #[test]
    fn vectors_come_back_in_index_order_whatever_stands_around_them() {
        let document = r#" { "note": {"items": [NOTE]}, "items": [
            {"vector": [ 1 , 2.5e0 ], "x": [{}], "index": 2},
            {"\u0069ndex": 0, "vector": [-0, -0.0]},
            {"index": 1, "vector": [1e-9, -1e-9]} ], "usage": null } "#;
        let document = document.replace("NOTE", r#""index", 1"#);
        assert_eq!(
            plain(&document).unwrap(),
            ["[0.0,-0.0]", "[0.0,-0.0]", "[1.0,2.5]"]
        );
        assert_eq!(plain(r#"{"items":[]}"#).unwrap(), Vec::<String>::new());
    }

    #[test]
    fn cutting_comes_before_normalising() {
        let document = r#"{"items":[{"index":0,"vector":[3,4,1e999]}]}"#;
        let options = TextOptions {
            normalize: true,
            ..cut(2)
        };
        assert_eq!(text(document, options).unwrap(), ["[0.6,0.8]"]);
        assert_eq!(
            text(document, cut(3)),
            Err(VectorError::NotFinite { item: 0 })
        );
        let shorter = r#"{"items":[{"index":0,"vector":[3,4]}]}"#;
        assert_eq!(
            text(shorter, cut(3)),
            Err(VectorError::WrongLength { item: 0 })
        );
    }

    #[test]
    fn lengths_of_zero_and_infinity() {
        let options = TextOptions {
            normalize: true,
            ..TextOptions::default()
        };
        let zero = r#"{"items":[{"index":0,"vector":[0.0,-0.0,1e-200]}]}"#;
        assert_eq!(
            text(zero, options).unwrap(),
            ["[0.000000,-0.000000,0.000000]"]
        );
        let huge = r#"{"items":[{"index":0,"vector":[1e200]}]}"#;
        assert_eq!(text(huge, options), Err(VectorError::NotFinite { item: 0 }));
    }

    #[test]
    fn every_irregularity_has_its_error() {
        let item = |body: &str| format!(r#"{{"items":[{{{body}}}]}}"#);
        for (document, error) in [
            ("[]".into(), VectorError::Document(ScanError::NotAnObject)),
            ("{}".into(), VectorError::NoItems),
            (
                r#"{"items":[],"items":[]}"#.into(),
                VectorError::RepeatedMember,
            ),
            (
                item(r#""index":0"#),
                VectorError::IncompleteItem { item: 0 },
            ),
            (
                item(r#""vector":[1]"#),
                VectorError::IncompleteItem { item: 0 },
            ),
            (
                item(r#""index":0,"index":0,"vector":[1]"#),
                VectorError::RepeatedMember,
            ),
            (
                item(r#""vector":[1],"index":0,"vector":[1]"#),
                VectorError::RepeatedMember,
            ),
            (
                item(r#""index":1,"vector":[1]"#),
                VectorError::WrongIndex { item: 0 },
            ),
            (
                item(r#""index":-1,"vector":[1]"#),
                VectorError::WrongIndex { item: 0 },
            ),
            (
                item(r#""index":0.0,"vector":[1]"#),
                VectorError::WrongIndex { item: 0 },
            ),
            (
                item(r#""index":0,"vector":[]"#),
                VectorError::WrongLength { item: 0 },
            ),
            (
                item(r#""index":0,"vector":[1e309]"#),
                VectorError::NotFinite { item: 0 },
            ),
            (
                item(r#""index":0,"vector":[1]},{"index":0,"vector":[1]"#),
                VectorError::WrongIndex { item: 1 },
            ),
            (
                item(r#""index":0,"vector":[1]},{"index":1,"vector":[1,2]"#),
                VectorError::WrongLength { item: 1 },
            ),
        ] {
            assert_eq!(plain(&document), Err(error), "{document}");
        }
        for value in [
            "null",
            "true",
            "\"1\"",
            "[1]",
            "NaN",
            "-Infinity",
            "{}",
            "01",
            "1.",
        ] {
            for body in [
                format!(r#""index":0,"vector":[{value}]"#),
                format!(r#""index":{value},"vector":[1]"#),
            ] {
                assert!(
                    matches!(plain(&item(&body)), Err(VectorError::Document(_))),
                    "{body}"
                );
            }
        }
        let nan_elsewhere = r#"{"items":[],"other":[NaN]}"#;
        assert!(matches!(
            plain(nan_elsewhere),
            Err(VectorError::Document(_))
        ));
        let options = TextOptions {
            decimals: 18,
            ..TextOptions::default()
        };
        assert_eq!(
            text("{}", options),
            Err(VectorError::TooManyDecimals { decimals: 18 })
        );
    }

    #[test]
    fn the_steps_one_by_one_give_the_text_of_the_one_pass() {
        let document = br#"{"items":[{"index":1,"vector":[0.1,0.7,-3]},
            {"index":0,"vector":[1e-3,2.25,5]}]}"#;
        let options = TextOptions {
            normalize: true,
            ..TextOptions::default()
        };
        let mut vectors = parse_vectors(document).unwrap();
        assert!(vectors.iter_mut().all(|vector| normalize(vector)));
        let texts: Vec<_> = vectors
            .iter()
            .map(|vector| vector_text(vector, 6))
            .collect();
        assert_eq!(vectors_to_text(document, &options).unwrap(), texts);
    }

    #[test]
    fn threads_change_nothing_but_who_works() {
        let query: Vec<f64> = (0..7).map(|n| f64::from(n) / 3.0 - 1.0).collect();
        let matrix: Vec<f64> = (0..7 * 101)
            .map(|n| f64::from(n % 37) / 7.0 - 2.0)
            .collect();
        let expected = dot_many(&matrix, &query).unwrap();
        assert_eq!(expected.len(), 101);
        for threads in [1, 2, 3, 8, 100, 101, 1000] {
            let threads = NonZeroUsize::new(threads).unwrap();
            assert_eq!(
                dot_many_threads(&matrix, &query, threads).unwrap(),
                expected
            );
            assert_eq!(
                dot_many_threads(&[], &query, threads).unwrap(),
                Vec::<f64>::new()
            );
            assert!(dot_many_threads(&matrix[1..], &query, threads).is_err());
        }
    }

    #[test]
    fn shapes_that_do_not_fit_are_errors() {
        assert_eq!(dot_many(&[], &[1.0]), Ok(vec![]));
        assert_eq!(
            dot_many(&[1.0], &[]),
            Err(ShapeError {
                matrix: 1,
                query: 0
            })
        );
        assert_eq!(
            dot_many(&[1.0; 3], &[1.0; 2]),
            Err(ShapeError {
                matrix: 3,
                query: 2
            })
        );
    }
}
