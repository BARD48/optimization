//! Fixed decimals, exact by construction.
//!
//! A float is an integer times a power of two. Multiplied by a power of ten it is still an exact
//! integer division, so the rounding is decided on the exact value: to the nearest, and to the
//! even neighbour when both are equally near. That is what C's `printf("%.6f")` and Python's
//! `format(x, ".6f")` print, digit for digit.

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
