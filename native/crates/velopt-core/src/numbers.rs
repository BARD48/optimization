//! Fixed decimals, exact by construction.
//!
//! A float is an integer times a power of two. Multiplied by a power of ten it is still an exact
//! integer division, so the rounding is decided on the exact value: to the nearest, and to the
//! even neighbour when both are equally near. That is what C's `printf("%.6f")` and Python's
//! `format(x, ".6f")` print, digit for digit.
//!
//! Numbers that are text already are checked without converting them, and long ones in steps of
//! eight digits: see [`digit_run`].

use std::error::Error;
use std::fmt;
use std::io::Write;

/// The largest number of decimals the functions of this module write.
pub const MAX_DECIMALS: usize = 17;

const POWERS: [u64; MAX_DECIMALS + 1] = {
    let mut powers = [1; MAX_DECIMALS + 1];
    let mut at = 1;
    while at <= MAX_DECIMALS {
        powers[at] = powers[at - 1] * 10;
        at += 1;
    }
    powers
};

const FRACTION_BITS: u32 = 52;
const HIDDEN_BIT: u64 = 1 << FRACTION_BITS;

/// Why numbers were not written.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[non_exhaustive]
pub enum NumberError {
    /// The value at this index is NaN or infinite.
    NotFinite {
        /// Its place in the input.
        index: usize,
    },
    /// More than [`MAX_DECIMALS`] decimals were asked for.
    TooManyDecimals {
        /// What was asked for.
        decimals: usize,
    },
}

impl fmt::Display for NumberError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotFinite { index } => write!(f, "the number at index {index} is not finite"),
            Self::TooManyDecimals { decimals } => {
                write!(f, "{decimals} decimals are more than {MAX_DECIMALS}")
            }
        }
    }
}

impl Error for NumberError {}

/// Why a text is not a list of numbers. `at` is a byte offset.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[non_exhaustive]
pub enum NumberListError {
    /// The separator may be part of a number, so the list would have two meanings.
    BadSeparator,
    /// What starts here is not a number, or something else follows it.
    NotANumber {
        /// Where the entry starts.
        at: usize,
    },
}

impl fmt::Display for NumberListError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::BadSeparator => write!(f, "a number may hold the separator"),
            Self::NotANumber { at } => write!(f, "the entry at byte {at} is not a number"),
        }
    }
}

impl Error for NumberListError {}

/// Every byte of a word set to `byte`.
const fn repeated(byte: u8) -> u64 {
    u64::from_ne_bytes([byte; 8])
}

/// The top bit of each byte that is not a digit; all other bits are clear.
///
/// The digits are the bytes from 0x30 to 0x39. After an exclusive or with 0x30 they are the values
/// from 0 to 9, and every other byte is 10 or more. Adding 0x76 to the lower seven bits sets the
/// top bit from 10 on. The largest sum is 0xF5, so no byte carries into the next one.
const fn not_digits(word: u64) -> u64 {
    let value = word ^ repeated(b'0');
    (((value & repeated(0x7F)) + repeated(0x76)) | value) & repeated(0x80)
}

/// So many digits are looked at one by one before [`digit_run`] turns to words.
///
/// Whole numbers, dates, seconds since 1970 and six decimals stay below it, so they never pay for a
/// word. The digits of a float printed in full go beyond it.
const SINGLE_DIGITS: usize = 12;

/// How many of the first bytes are ASCII digits.
///
/// The first twelve are looked at one by one, and only what is longer in words of eight. The
/// processor guesses where a short run ends and works ahead; an end that comes out of a word has to
/// be computed before anything behind it can start.
///
/// ```
/// use velopt_core::numbers::digit_run;
///
/// assert_eq!(digit_run(b"1234567890123,5"), 13);
/// assert_eq!(digit_run(b"-1"), 0);
/// ```
#[inline]
pub fn digit_run(bytes: &[u8]) -> usize {
    let mut at = 0;
    while at < bytes.len() && bytes[at].is_ascii_digit() {
        at += 1;
        if at == SINGLE_DIGITS {
            return at + digit_run_wordwise(&bytes[at..]);
        }
    }
    at
}

/// The same as [`digit_run`], in words of eight bytes from the start. For comparison, and for texts
/// in which nearly all runs are longer than 20 digits.
#[inline]
pub fn digit_run_wordwise(bytes: &[u8]) -> usize {
    let mut rest = bytes;
    while let Some((eight, behind)) = rest.split_first_chunk::<8>() {
        // Little-endian, so the first byte of the text is the lowest one of the word.
        let other = not_digits(u64::from_le_bytes(*eight));
        if other != 0 {
            return bytes.len() - rest.len() + other.trailing_zeros() as usize / 8;
        }
        rest = behind;
    }
    bytes.len() - rest.len() + digit_run_bytewise(rest)
}

/// The same as [`digit_run`], one byte after another. For comparison.
#[inline]
pub fn digit_run_bytewise(bytes: &[u8]) -> usize {
    let other = bytes.iter().position(|byte| !byte.is_ascii_digit());
    other.unwrap_or(bytes.len())
}

/// The length of the number the text starts with, written as in JSON, or `None`.
fn number_length(text: &[u8], run: impl Fn(&[u8]) -> usize) -> Option<usize> {
    let mut at = usize::from(text.first() == Some(&b'-'));
    let whole = run(&text[at..]);
    if whole == 0 || (whole > 1 && text[at] == b'0') {
        return None;
    }
    at += whole;
    if text.get(at) == Some(&b'.') {
        let decimals = run(&text[at + 1..]);
        if decimals == 0 {
            return None;
        }
        at += 1 + decimals;
    }
    if matches!(text.get(at), Some(b'e' | b'E')) {
        at += 1 + usize::from(matches!(text.get(at + 1), Some(b'+' | b'-')));
        let exponent = run(&text[at..]);
        if exponent == 0 {
            return None;
        }
        at += exponent;
    }
    Some(at)
}

/// Checks that a text is a list of numbers, written as in JSON, with one byte between them, and
/// counts them. An empty text is a list of none. Nothing is converted, and spaces are not allowed.
///
/// ```
/// use velopt_core::numbers::{NumberListError, count_numbers};
///
/// assert_eq!(count_numbers(b"0.25,-3,1e-7", b','), Ok(3));
/// assert_eq!(count_numbers(b"0.25,,3", b','), Err(NumberListError::NotANumber { at: 5 }));
/// ```
pub fn count_numbers(text: &[u8], separator: u8) -> Result<usize, NumberListError> {
    count_numbers_by(text, separator, digit_run)
}

/// [`count_numbers`] with another way to find the end of a run of digits, for comparison.
pub fn count_numbers_by(
    text: &[u8],
    separator: u8,
    run: impl Fn(&[u8]) -> usize,
) -> Result<usize, NumberListError> {
    if separator.is_ascii_digit() || b"+-.eE".contains(&separator) {
        return Err(NumberListError::BadSeparator);
    }
    if text.is_empty() {
        return Ok(0);
    }
    let (mut at, mut count) = (0, 0);
    loop {
        let wrong = NumberListError::NotANumber { at };
        let end = at + number_length(&text[at..], &run).ok_or(wrong)?;
        count += 1;
        match text.get(end) {
            None => return Ok(count),
            Some(&byte) if byte == separator => at = end + 1,
            Some(_) => return Err(wrong),
        }
    }
}

/// Appends `value` in decimal, with at least `width` digits.
fn push_digits(out: &mut Vec<u8>, mut value: u64, width: usize) {
    let mut digits = [b'0'; 20];
    let mut at = digits.len();
    while value > 0 {
        at -= 1;
        digits[at] = b'0' + (value % 10) as u8;
        value /= 10;
    }
    out.extend_from_slice(&digits[at.min(digits.len().saturating_sub(width))..]);
}

/// Appends a finite value with `decimals` (at most [`MAX_DECIMALS`]) digits after the point.
pub(crate) fn push_fixed(out: &mut Vec<u8>, value: f64, decimals: usize) {
    let bits = value.to_bits();
    if value.is_sign_negative() {
        out.push(b'-');
    }
    let fraction = bits & (HIDDEN_BIT - 1);
    // value == mantissa * 2^exponent, exactly.
    let (mantissa, exponent) = match (bits >> FRACTION_BITS) as i32 & 0x7FF {
        0 => (fraction, -1074),
        biased => (fraction | HIDDEN_BIT, biased - 1075),
    };
    let power = POWERS[decimals.min(MAX_DECIMALS)];
    let (whole, rest) = if exponent < 0 {
        // Below 2^53 * 10^17 < 2^110, so nothing is lost and a shift of 128 or more leaves nothing.
        let scaled = u128::from(mantissa) * u128::from(power);
        let shift = exponent.unsigned_abs();
        let mut units = scaled.checked_shr(shift).unwrap_or(0);
        if shift < u128::BITS {
            let lost = scaled & ((1 << shift) - 1);
            let half = 1 << (shift - 1);
            if lost > half || (lost == half && units & 1 == 1) {
                units += 1;
            }
        }
        match u64::try_from(units) {
            Ok(units) => (units / power, units % power),
            // The whole part is at most 2^53 and the rest is below 10^17: both fit.
            Err(_) => (
                (units / u128::from(power)) as u64,
                (units % u128::from(power)) as u64,
            ),
        }
    } else if exponent <= 11 {
        (mantissa << exponent, 0)
    } else {
        // A whole number of more than 64 bits: there is nothing to round, only digits to print.
        // Writing to a Vec cannot fail.
        let _ = write!(out, "{:.0}", value.abs());
        push_rest(out, 0, decimals);
        return;
    };
    push_digits(out, whole, 1);
    push_rest(out, rest, decimals);
}

fn push_rest(out: &mut Vec<u8>, rest: u64, decimals: usize) {
    if decimals > 0 {
        out.push(b'.');
        push_digits(out, rest, decimals);
    }
}

/// Writes every value with `decimals` digits after the point and `separator` in between.
///
/// Rounds half to even on the exact binary value: `0.125` with two decimals is `0.12`, and `0.375`
/// is `0.38`. A negative value that rounds to zero keeps its sign, as in C: `-0.00`.
///
/// ```
/// use velopt_core::numbers::join_fixed;
///
/// assert_eq!(join_fixed(&[1.0, -0.125, 2e-9], 2, ", ")?, "1.00, -0.12, 0.00");
/// assert!(join_fixed(&[f64::NAN], 2, ",").is_err());
/// # Ok::<(), velopt_core::numbers::NumberError>(())
/// ```
pub fn join_fixed(values: &[f64], decimals: usize, separator: &str) -> Result<String, NumberError> {
    if decimals > MAX_DECIMALS {
        return Err(NumberError::TooManyDecimals { decimals });
    }
    // A guess for numbers around one; longer ones make the text grow.
    let each = decimals + 4 + separator.len();
    let mut out = Vec::with_capacity(values.len().saturating_mul(each).min(1 << 24));
    for (index, &value) in values.iter().enumerate() {
        if !value.is_finite() {
            return Err(NumberError::NotFinite { index });
        }
        if index > 0 {
            out.extend_from_slice(separator.as_bytes());
        }
        push_fixed(&mut out, value, decimals);
    }
    Ok(crate::into_text(out))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixed(value: f64, decimals: usize) -> String {
        join_fixed(&[value], decimals, "").unwrap()
    }

    /// The same rounding by another road: write all digits of the exact value, then round the text.
    fn by_text(value: f64, decimals: usize) -> String {
        // 1074 decimals show every finite float exactly.
        let exact = format!("{:.1074}", value.abs());
        let point = exact.find('.').unwrap();
        let mut digits: Vec<u8> = exact.bytes().filter(|b| *b != b'.').collect();
        let lost = digits.split_off(point + decimals);
        let half = lost[0] == b'5' && lost[1..].iter().all(|d| *d == b'0');
        let odd = digits.last().is_some_and(|d| d % 2 == 1);
        if (lost[0] >= b'5' && !half) || (half && odd) {
            let mut at = digits.len();
            loop {
                if at == 0 {
                    digits.insert(0, b'1');
                    break;
                }
                at -= 1;
                if digits[at] == b'9' {
                    digits[at] = b'0';
                } else {
                    digits[at] += 1;
                    break;
                }
            }
        }
        let mut text = String::from_utf8(digits).unwrap();
        if decimals > 0 {
            text.insert(text.len() - decimals, '.');
        }
        if value.is_sign_negative() {
            text.insert(0, '-');
        }
        text
    }

    #[test]
    fn exact_halves_go_to_the_even_neighbour() {
        for (value, decimals, text) in [
            (0.125, 2, "0.12"),
            (0.375, 2, "0.38"),
            (0.5, 0, "0"),
            (1.5, 0, "2"),
            (2.5, 0, "2"),
            (-2.5, 0, "-2"),
            (0.0009765625, 9, "0.000976562"),
            (0.0029296875, 9, "0.002929688"),
            (2251799813685248.5, 0, "2251799813685248"),
            (2251799813685249.5, 0, "2251799813685250"),
            (2.5e-7, 6, "0.000000"),
            (1.5e-6, 6, "0.000002"),
            (9.9999995, 6, "9.999999"),
            (0.99999951, 6, "1.000000"),
        ] {
            assert_eq!(
                fixed(value, decimals),
                text,
                "{value} with {decimals} decimals"
            );
            assert_eq!(by_text(value, decimals), text, "the check itself, {value}");
        }
    }

    #[test]
    fn signs_zeros_and_extremes() {
        assert_eq!(fixed(0.0, 6), "0.000000");
        assert_eq!(fixed(-0.0, 6), "-0.000000");
        assert_eq!(fixed(-1e-9, 6), "-0.000000");
        assert_eq!(fixed(5e-324, 17), "0.00000000000000000");
        assert_eq!(fixed(1e22, 1), "10000000000000000000000.0");
        assert_eq!(fixed(9007199254740992.0, 3), "9007199254740992.000");
        assert_eq!(fixed(18446744073709551616.0, 2), "18446744073709551616.00");
        assert_eq!(fixed(18446744073709549568.0, 0), "18446744073709549568");
        for value in [f64::MAX, f64::MIN, f64::MIN_POSITIVE, 1e300, -1e17] {
            for decimals in [0, 1, 6, 17] {
                assert_eq!(fixed(value, decimals), by_text(value, decimals), "{value}");
            }
        }
    }

    #[test]
    fn random_bits_and_every_kind_of_half_agree_with_the_long_way() {
        let mut state = 0x9E37_79B9_7F4A_7C15_u64;
        let mut random = || {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            state
        };
        for round in 0..1500 {
            let decimals = round % (MAX_DECIMALS + 1);
            let anything = f64::from_bits(random());
            let usual = (random() >> 11) as f64 / (1_u64 << 53) as f64 * 64.0 - 32.0;
            // An odd number of halves of the last place: a tie whenever it is exact.
            let tie = (random() % 100_000 * 2 + 1) as f64 / f64::powi(2.0, decimals as i32 + 1);
            for value in [anything, usual, tie, -tie] {
                if value.is_finite() {
                    assert_eq!(
                        fixed(value, decimals),
                        by_text(value, decimals),
                        "{value:e}"
                    );
                }
            }
        }
    }

    #[test]
    fn every_byte_at_every_place_of_a_word() {
        for byte in 0..=u8::MAX {
            for place in 0..24 {
                for around in *b"059" {
                    let mut text = [around; 24];
                    text[place] = byte;
                    let expected = if byte.is_ascii_digit() { 24 } else { place };
                    assert_eq!(digit_run(&text), expected, "byte {byte} at {place}");
                    assert_eq!(digit_run_wordwise(&text), expected, "byte {byte} at {place}");
                    assert_eq!(digit_run_bytewise(&text), expected);
                }
            }
        }
    }

    #[test]
    fn two_other_bytes_in_one_word_and_every_length() {
        for (first, second) in [(0, 255), (255, 0), (0x2F, 0x3A), (0x3A, 0x2F), (0xB0, 0xB9)] {
            for one in 0..8 {
                for two in one + 1..8 {
                    let mut text = *b"01234567";
                    (text[one], text[two]) = (first, second);
                    assert_eq!(digit_run_wordwise(&text), one);
                    // The same word behind the digits that are looked at one by one.
                    let mut behind = [b'1'; SINGLE_DIGITS + 8];
                    behind[SINGLE_DIGITS..].copy_from_slice(&text);
                    assert_eq!(digit_run(&behind), SINGLE_DIGITS + one);
                }
            }
        }
        let long = [b'7'; 40];
        for start in 0..40 {
            for end in start..40 {
                assert_eq!(digit_run(&long[start..end]), end - start);
                assert_eq!(digit_run_wordwise(&long[start..end]), end - start);
            }
        }
    }

    #[test]
    fn lists_of_numbers() {
        for run in [digit_run, digit_run_wordwise, digit_run_bytewise] {
            let count = |text: &str| count_numbers_by(text.as_bytes(), b',', run);
            assert_eq!(count(""), Ok(0));
            assert_eq!(count("0"), Ok(1));
            assert_eq!(count("-0.0,12345678901234567890,1E+5,2e-10,3e7"), Ok(5));
            for (text, at) in [
                (",", 0),
                ("1,", 2),
                ("1,,2", 2),
                ("1, 2", 2),
                ("1,01", 2),
                ("1,-", 2),
                ("1,.5", 2),
                ("1,5.", 2),
                ("1,5.e3", 2),
                ("1,5e", 2),
                ("1,5e+", 2),
                ("1,+5", 2),
                ("1,5 ", 2),
                ("12345678x,1", 0),
                ("1,NaN", 2),
                ("1,\u{661}", 2),
            ] {
                let wrong = Err(NumberListError::NotANumber { at });
                assert_eq!(count(text), wrong, "{text:?}");
            }
        }
        for separator in *b"0123456789+-.eE" {
            let refused = Err(NumberListError::BadSeparator);
            assert_eq!(count_numbers(b"1", separator), refused);
        }
        assert_eq!(count_numbers(b"1;2", b';'), Ok(2));
        assert_eq!(count_numbers(b"1\n2\n", b'\n').ok(), None);
    }

    #[test]
    fn what_cannot_be_written_is_an_error() {
        assert_eq!(join_fixed(&[], 6, ","), Ok(String::new()));
        assert_eq!(join_fixed(&[1.0, 2.0], 0, ""), Ok("12".into()));
        assert_eq!(
            join_fixed(&[1.0, 2.0], 1, "\u{e7}"),
            Ok("1.0\u{e7}2.0".into())
        );
        assert_eq!(
            join_fixed(&[1.0, f64::INFINITY], 6, ","),
            Err(NumberError::NotFinite { index: 1 })
        );
        assert_eq!(
            join_fixed(&[1.0], 18, ","),
            Err(NumberError::TooManyDecimals { decimals: 18 })
        );
    }
}
