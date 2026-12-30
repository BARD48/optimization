//! The compiled part of the Python package `velopt`, imported as `velopt._native`.
//!
//! Every function here follows one rule: **decline, never guess.** It returns `None` for anything
//! it is not certain about, and the Python code that called it then answers from the original
//! input. So results and exceptions are the same with and without this library. The callers check
//! options such as sizes and levels before they call.
//!
//! Work happens without the interpreter lock where the input cannot change meanwhile: it is
//! `bytes` or `str`, which nobody can write to, or a copy. Where a writable buffer is read in
//! place, the lock is kept, and the function says so.
//!
//! A panic is contained and becomes `None`. An abort, a stack overflow or a memory fault cannot be
//! contained by anybody.

use std::num::NonZeroUsize;

use pyo3::buffer::{Element, PyBuffer, PyUntypedBuffer};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyMemoryView, PyString};

use velopt::containment::contained;
use velopt::imaging::{Image, Pixel, PngOptions, RowFilter};
use velopt::vectors::TextOptions;
use velopt::{imaging, numbers, serialization, text, vectors};

/// Runs `work` without the interpreter lock.
fn released<T: Send>(py: Python<'_>, work: impl FnOnce() -> Option<T> + Send) -> Option<T> {
    py.detach(|| contained(work))
}

/// A one-dimensional, contiguous, aligned Python buffer of `T`.
///
/// Python's bookkeeping keeps the memory where it is until this value is dropped, which happens
/// before each function returns.
struct View<T: Element> {
    buffer: PyBuffer<T>,
    /// The memory belongs to a `bytes` object, so nothing can write to it.
    frozen: bool,
}

impl<T: Element> View<T> {
    /// `letter` is the format in the notation of Python's `struct` module.
    fn open(object: &Bound<'_, PyAny>, letter: u8) -> Option<Self> {
        let buffer = PyUntypedBuffer::get(object).ok()?;
        // Checked here, because a format with the other byte order must not pass.
        let known = match buffer.format().to_bytes() {
            [only] | [b'@' | b'=', only] => *only == letter,
            _ => false,
        };
        if !known || buffer.dimensions() != 1 || !buffer.is_c_contiguous() {
            return None;
        }
        Some(Self {
            // This also checks the size and the alignment of the elements.
            buffer: buffer.into_typed().ok()?,
            frozen: is_frozen(object),
        })
    }

    /// The elements where they are.
    ///
    /// # Safety
    ///
    /// Nobody may write to the buffer while the slice is in use: either it is `frozen`, or the
    /// interpreter lock is held all that time.
    unsafe fn in_place(&self) -> Option<&[T]> {
        let elements = self.buffer.as_slice_ptr()?;
        // SAFETY: the pointer is not null, is aligned (`into_typed` checked it) and spans
        // `item_count` elements that stay allocated while `self.buffer` is held. The caller
        // promises that nobody writes to them.
        Some(unsafe { elements.as_ref() })
    }

    /// The elements, readable without the lock: in place if nobody can write to them, else copied.
    fn settled<'a>(&'a self, py: Python<'_>, copy: &'a mut Vec<T>) -> Option<&'a [T]> {
        if self.frozen {
            // SAFETY: the memory belongs to a `bytes` object.
            return unsafe { self.in_place() };
        }
        *copy = self.buffer.to_vec(py).ok()?;
        Some(copy)
    }
}

/// Whether the object is `bytes`, or a view of `bytes`.
fn is_frozen(object: &Bound<'_, PyAny>) -> bool {
    if object.is_instance_of::<PyMemoryView>() {
        let base = object.getattr("obj");
        return base.is_ok_and(|base| base.is_exact_instance_of::<PyBytes>());
    }
    object.is_exact_instance_of::<PyBytes>()
}

/// Checks a JSON document and returns the first and the last-plus-one byte of the value of its last
/// top-level member with this name, or (-1, -1) if a valid document has none. Lock released.
#[pyfunction]
fn find_member(data: &Bound<'_, PyBytes>, name: &Bound<'_, PyString>) -> Option<(isize, isize)> {
    let name = name.to_str().ok()?;
    let document = data.as_bytes();
    let found = released(data.py(), || {
        serialization::find_member(document, name).ok()
    })?;
    match found {
        Some(span) => Some((span.start.try_into().ok()?, span.end.try_into().ok()?)),
        None => Some((-1, -1)),
    }
}

/// The text "[v,v,...]" of each numbered vector of a JSON answer, in index order. Lock released.
#[pyfunction]
fn vectors_to_text(
    data: &Bound<'_, PyBytes>,
    dims: Option<usize>,
    normalize: bool,
    decimals: usize,
) -> Option<Vec<String>> {
    let dims = match dims {
        Some(dims) => Some(NonZeroUsize::new(dims)?),
        None => None,
    };
    let options = TextOptions {
        dims,
        normalize,
        decimals,
    };
    let document = data.as_bytes();
    released(data.py(), || {
        vectors::vectors_to_text(document, &options).ok()
    })
}

/// The numbered vectors of a JSON answer as lists of floats, in index order. Lock released.
#[pyfunction]
fn parse_vectors(data: &Bound<'_, PyBytes>) -> Option<Vec<Vec<f64>>> {
    let document = data.as_bytes();
    released(data.py(), || vectors::parse_vectors(document).ok())
}

/// Each list of floats divided by its length; one of length zero as it is. Lock released.
#[pyfunction]
fn normalize_vectors(py: Python<'_>, rows: &Bound<'_, PyAny>) -> Option<Vec<Vec<f64>>> {
    let mut rows: Vec<Vec<f64>> = rows.extract().ok()?;
    released(py, move || {
        let finite = rows.iter_mut().all(|row| vectors::normalize(row));
        finite.then_some(rows)
    })
}

/// The text "[v,v,...]" of each list of floats. Lock released.
#[pyfunction]
fn format_vectors(py: Python<'_>, rows: &Bound<'_, PyAny>, decimals: usize) -> Option<Vec<String>> {
    let rows: Vec<Vec<f64>> = rows.extract().ok()?;
    released(py, || {
        let texts = rows.iter().map(|row| {
            let joined = numbers::join_fixed(row, decimals, ",")?;
            Ok::<_, numbers::NumberError>(format!("[{joined}]"))
        });
        texts.collect::<Result<_, _>>().ok()
    })
}

/// The numbers of a buffer of doubles, with fixed decimals and a separator. Lock released; a
/// buffer that somebody could write to is copied first.
#[pyfunction]
fn join_fixed(
    values: &Bound<'_, PyAny>,
    decimals: usize,
    separator: &Bound<'_, PyString>,
) -> Option<String> {
    let py = values.py();
    let separator = separator.to_str().ok()?;
    let view = View::<f64>::open(values, b'd')?;
    let mut copy = Vec::new();
    let values = view.settled(py, &mut copy)?;
    released(py, || numbers::join_fixed(values, decimals, separator).ok())
}

/// How many numbers a list has, written as in JSON with one byte in between; None if it is no such
/// list. `way` is "mixed", or for comparison "words" (digits eight at a time from the start) or
/// "bytes" (one by one). Lock released.
#[pyfunction]
fn count_numbers(data: &Bound<'_, PyBytes>, separator: u8, way: &str) -> Option<usize> {
    let text = data.as_bytes();
    released(data.py(), || match way {
        "mixed" => numbers::count_numbers(text, separator).ok(),
        "words" => numbers::count_numbers_by(text, separator, numbers::digit_run_wordwise).ok(),
        "bytes" => numbers::count_numbers_by(text, separator, numbers::digit_run_bytewise).ok(),
        _ => None,
    })
}

/// The dot product of a query with every row of a matrix, both buffers of doubles read in place.
/// The lock is released only if both are views of `bytes`. More `threads` may share the work.
#[pyfunction]
#[pyo3(signature = (matrix, query, threads = 1))]
fn dot_many(
    matrix: &Bound<'_, PyAny>,
    query: &Bound<'_, PyAny>,
    threads: usize,
) -> Option<Vec<f64>> {
    let py = matrix.py();
    let threads = NonZeroUsize::new(threads)?;
    let matrix = View::<f64>::open(matrix, b'd')?;
    let query = View::<f64>::open(query, b'd')?;
    let frozen = matrix.frozen && query.frozen;
    // SAFETY: the lock is released below only if both buffers are frozen. Threads that share the
    // work end before this one goes on, so the lock is held for them too.
    let (rows, column) = unsafe { (matrix.in_place()?, query.in_place()?) };
    let work = || vectors::dot_many_threads(rows, column, threads).ok();
    if frozen {
        released(py, work)
    } else {
        contained(work)
    }
}

/// The sum of the squares of a buffer of doubles, read in place. The lock is kept.
#[pyfunction]
fn sum_of_squares(values: &Bound<'_, PyAny>) -> Option<f64> {
    let view = View::<f64>::open(values, b'd')?;
    // SAFETY: the lock is held until the slice is no longer used.
    let values = unsafe { view.in_place() }?;
    contained(|| Some(vectors::sum_of_squares(values)))
}

/// The same for a sequence of floats, each of which is asked for and converted. The lock is kept.
#[pyfunction]
fn sum_of_squares_of_objects(values: &Bound<'_, PyAny>) -> Option<f64> {
    let values: Vec<f64> = values.extract().ok()?;
    contained(|| Some(vectors::sum_of_squares(&values)))
}

/// A PNG file from raw 8 bit pixels in a buffer of bytes. Lock released; a buffer that somebody
/// could write to is copied first.
#[pyfunction]
fn encode_png<'py>(
    pixels: &Bound<'py, PyAny>,
    width: u32,
    height: u32,
    channels: u8,
    stride: usize,
    level: u32,
    up: bool,
) -> Option<Bound<'py, PyBytes>> {
    let py = pixels.py();
    let pixel = match channels {
        1 => Pixel::Grey,
        2 => Pixel::GreyAlpha,
        3 => Pixel::Rgb,
        4 => Pixel::Rgba,
        _ => return None,
    };
    let view = View::<u8>::open(pixels, b'B')?;
    let mut copy = Vec::new();
    let image = Image {
        pixels: view.settled(py, &mut copy)?,
        width,
        height,
        pixel,
        stride: Some(stride),
    };
    let options = PngOptions {
        level,
        row_filter: if up { RowFilter::Up } else { RowFilter::None },
        // The caller has its own limit and has checked it.
        max_pixels: u64::MAX,
    };
    let file = released(py, || imaging::encode_png(&image, &options).ok())?;
    Some(PyBytes::new(py, &file))
}

/// Finds whole words of a fixed list in ASCII text. Made by `word_scanner`; safe to share.
#[pyclass(frozen, module = "velopt._native")]
struct WordScanner {
    scanner: text::WordScanner,
    /// The number each word had in the caller's list.
    numbers: Vec<usize>,
}

#[pymethods]
impl WordScanner {
    /// (start, end, word number) of every known word, or None if the text is not ASCII. Lock
    /// released.
    fn find(&self, text: &Bound<'_, PyString>) -> Option<Vec<(usize, usize, usize)>> {
        let py = text.py();
        let text = text.to_str().ok()?;
        released(py, || {
            let found = self.scanner.find(text).ok()?;
            let places = found
                .iter()
                .map(|word| (word.start, word.end, self.numbers[word.number]));
            Some(places.collect())
        })
    }
}

/// Prepares a list of words. Those with letters outside ASCII are left out: no ASCII text holds
/// them.
#[pyfunction]
fn word_scanner(words: &Bound<'_, PyAny>, ignore_case: bool) -> Option<WordScanner> {
    let words: Vec<String> = words.extract().ok()?;
    contained(|| {
        let ascii = words.iter().enumerate().filter(|(_, word)| word.is_ascii());
        let (numbers, words): (Vec<usize>, Vec<&String>) = ascii.unzip();
        let scanner = text::WordScanner::new(&words, ignore_case).ok()?;
        Some(WordScanner { scanner, numbers })
    })
}

/// Compiled versions of some Velopt functions. Each returns None for input it leaves to Python.
#[pymodule(gil_used = true)]
mod _native {
    use pyo3::prelude::*;

    #[pymodule_export]
    use super::{
        WordScanner, count_numbers, dot_many, encode_png, find_member, format_vectors, join_fixed,
        normalize_vectors, parse_vectors, sum_of_squares, sum_of_squares_of_objects,
        vectors_to_text, word_scanner,
    };

    #[pymodule_init]
    fn init(module: &Bound<'_, PyModule>) -> PyResult<()> {
        module.add("__version__", velopt::VERSION)
    }
}
