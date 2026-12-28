//! A JSON scanner that says where things are and builds nothing.
//!
//! It accepts what the JSON standard allows and the three words `NaN`, `Infinity` and `-Infinity`,
//! which Python's `json` module also reads. It never calls itself, so no document can exhaust the
//! stack.

use std::error::Error;
use std::fmt;

/// Containers may be nested this deep, the outermost one included.
pub const MAX_DEPTH: usize = 200;
/// An integer may have this many digits. Python can be told to refuse longer ones.
pub const MAX_INTEGER_DIGITS: usize = 640;

/// Why a document was not answered. `at` is a byte offset.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[non_exhaustive]
pub enum ScanError {
    /// The bytes are not UTF-8.
    NotUtf8,
    /// The document starts with a byte order mark.
    ByteOrderMark,
    /// The outermost value is not an object. The rest was not looked at.
    NotAnObject,
    /// More than [`MAX_DEPTH`] containers inside each other.
    TooDeep,
    /// An integer of more than [`MAX_INTEGER_DIGITS`] digits.
    LongInteger {
        /// Where the integer starts.
        at: usize,
    },
    /// A name holds half of a surrogate pair, which is no character.
    LoneSurrogate {
        /// Where the name starts.
        at: usize,
    },
    /// Not JSON, cut short, or followed by something else.
    Damaged {
        /// Where the scan could not go on.
        at: usize,
    },
}

impl fmt::Display for ScanError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotUtf8 => write!(f, "the document is not UTF-8"),
            Self::ByteOrderMark => write!(f, "the document starts with a byte order mark"),
            Self::NotAnObject => write!(f, "the document is not an object"),
            Self::TooDeep => write!(f, "more than {MAX_DEPTH} levels of nesting"),
            Self::LongInteger { at } => {
                write!(
                    f,
                    "an integer of more than {MAX_INTEGER_DIGITS} digits at byte {at}"
                )
            }
            Self::LoneSurrogate { at } => {
                write!(f, "half a surrogate pair in the name at byte {at}")
            }
            Self::Damaged { at } => write!(f, "not valid JSON at byte {at}"),
        }
    }
}

impl Error for ScanError {}

/// A string of the document: what stands between its quotes, escapes not resolved.
pub(crate) struct Text<'a> {
    raw: &'a [u8],
    escaped: bool,
    at: usize,
}

impl Text<'_> {
    /// Whether the string, its escapes resolved, equals `name`.
    pub(crate) fn is(&self, name: &str) -> Result<bool, ScanError> {
        if self.escaped {
            Ok(self.resolved()? == name.as_bytes())
        } else {
            Ok(self.raw == name.as_bytes())
        }
    }

    /// The scanner has checked every escape already, so only surrogates can be wrong here.
    fn resolved(&self) -> Result<Vec<u8>, ScanError> {
        let lone = ScanError::LoneSurrogate { at: self.at };
        let mut out = Vec::with_capacity(self.raw.len());
        let mut at = 0;
        while let Some(&byte) = self.raw.get(at) {
            if byte != b'\\' {
                out.push(byte);
                at += 1;
                continue;
            }
            match self.raw.get(at + 1) {
                Some(b'u') => {
                    let first = self.unit(at).ok_or(lone)?;
                    let mut code = first;
                    at += 6;
                    if (0xD800..0xDC00).contains(&first) {
                        let second = self.unit(at).filter(|unit| (0xDC00..0xE000).contains(unit));
                        code = 0x10000 + ((first - 0xD800) << 10) + (second.ok_or(lone)? - 0xDC00);
                        at += 6;
                    }
                    let letter = char::from_u32(code).ok_or(lone)?;
                    out.extend_from_slice(letter.encode_utf8(&mut [0; 4]).as_bytes());
                }
                Some(&escape) => {
                    out.push(match escape {
                        b'b' => 0x08,
                        b'f' => 0x0C,
                        b'n' => b'\n',
                        b'r' => b'\r',
                        b't' => b'\t',
                        itself => itself,
                    });
                    at += 2;
                }
                None => return Err(ScanError::Damaged { at: self.at }),
            }
        }
        Ok(out)
    }

    /// The four hexadecimal digits of the `\u` escape that starts at `at`, if one does.
    fn unit(&self, at: usize) -> Option<u32> {
        let digits = self.raw.get(at..at + 6)?.strip_prefix(b"\\u")?;
        u32::from_str_radix(std::str::from_utf8(digits).ok()?, 16).ok()
    }
}

/// A number of the document, as it is written.
pub(crate) struct Number<'a> {
    raw: &'a [u8],
    /// Written without a fraction and without an exponent.
    integer: bool,
}

impl Number<'_> {
    /// The nearest float; infinite when the number is too large for one. The integer `-0` is plain
    /// zero, because integers have no signed zero; `-0.0` is minus zero.
    pub(crate) fn nearest(&self) -> f64 {
        if self.integer && self.raw == b"-0" {
            return 0.0;
        }
        // The grammar of a JSON number is a subset of what `parse` reads, and `parse` rounds
        // correctly whatever the number of digits.
        std::str::from_utf8(self.raw)
            .ok()
            .and_then(|text| text.parse().ok())
            .unwrap_or(f64::NAN)
    }

    /// The value of an integer written without a sign, if it fits.
    pub(crate) fn as_index(&self) -> Option<u64> {
        if !self.integer || self.raw.first() == Some(&b'-') {
            return None;
        }
        std::str::from_utf8(self.raw).ok()?.parse().ok()
    }
}

/// How many bytes from the start are neither a quote, nor a backslash, nor a control character.
fn plain_run(bytes: &[u8]) -> usize {
    const ONES: u64 = 0x0101_0101_0101_0101;
    const HIGH: u64 = 0x8080_8080_8080_8080;
    // Eight bytes at a time. In each of the three tests the lowest marked byte is a true hit: a
    // borrow, the only source of a false mark, starts at a true hit and moves upwards.
    let below = |word: u64, limit: u64| word.wrapping_sub(ONES * limit) & !word & HIGH;
    let mut words = bytes.chunks_exact(8);
    let mut at = 0;
    for chunk in words.by_ref() {
        let mut eight = [0; 8];
        eight.copy_from_slice(chunk);
        let word = u64::from_le_bytes(eight);
        let quote = below(word ^ (ONES * u64::from(b'"')), 1);
        let backslash = below(word ^ (ONES * u64::from(b'\\')), 1);
        let hits = below(word, 0x20) | quote | backslash;
        if hits != 0 {
            return at + hits.trailing_zeros() as usize / 8;
        }
        at += 8;
    }
    let rest = words.remainder();
    let stop = rest
        .iter()
        .position(|&b| b < 0x20 || b == b'"' || b == b'\\');
    at + stop.unwrap_or(rest.len())
}

/// Steps through a document. Every method leaves `at` within the document or at its end.
pub(crate) struct Scanner<'a> {
    bytes: &'a [u8],
    at: usize,
    /// Whether `NaN`, `Infinity` and `-Infinity` are values.
    constants: bool,
}

impl<'a> Scanner<'a> {
    /// Checks the encoding of the whole document and stands before its first byte.
    pub(crate) fn new(document: &'a [u8]) -> Result<Self, ScanError> {
        if document.starts_with(b"\xEF\xBB\xBF") {
            return Err(ScanError::ByteOrderMark);
        }
        if std::str::from_utf8(document).is_err() {
            return Err(ScanError::NotUtf8);
        }
        Ok(Self {
            bytes: document,
            at: 0,
            constants: true,
        })
    }

    /// From here on `NaN`, `Infinity` and `-Infinity` are damage, as the JSON standard has it.
    pub(crate) fn without_constants(mut self) -> Self {
        self.constants = false;
        self
    }

    pub(crate) fn position(&self) -> usize {
        self.at
    }

    pub(crate) fn peek(&self) -> Option<u8> {
        self.bytes.get(self.at).copied()
    }

    pub(crate) fn space(&mut self) {
        while let Some(b' ' | b'\t' | b'\n' | b'\r') = self.peek() {
            self.at += 1;
        }
    }

    fn damaged(&self) -> ScanError {
        ScanError::Damaged { at: self.at }
    }

    /// Steps over `byte` if it comes next, and says whether it did.
    fn take(&mut self, byte: u8) -> bool {
        let next = self.peek() == Some(byte);
        self.at += usize::from(next);
        next
    }

    fn expect(&mut self, byte: u8) -> Result<(), ScanError> {
        if self.take(byte) {
            Ok(())
        } else {
            Err(self.damaged())
        }
    }

    /// Only whitespace may be left.
    pub(crate) fn end(&mut self) -> Result<(), ScanError> {
        self.space();
        if self.at == self.bytes.len() {
            Ok(())
        } else {
            Err(self.damaged())
        }
    }

    fn string(&mut self) -> Result<Text<'a>, ScanError> {
        self.expect(b'"')?;
        let start = self.at;
        let mut escaped = false;
        loop {
            self.at += plain_run(&self.bytes[self.at..]);
            match self.peek() {
                Some(b'"') => {
                    let raw = &self.bytes[start..self.at];
                    self.at += 1;
                    return Ok(Text {
                        raw,
                        escaped,
                        at: start,
                    });
                }
                Some(b'\\') => {
                    escaped = true;
                    self.escape()?;
                }
                _ => return Err(self.damaged()),
            }
        }
    }

    fn escape(&mut self) -> Result<(), ScanError> {
        let width = match self.bytes.get(self.at + 1) {
            Some(b'"' | b'\\' | b'/' | b'b' | b'f' | b'n' | b'r' | b't') => 2,
            Some(b'u') => {
                let digits = self.bytes.get(self.at + 2..self.at + 6);
                if !digits.is_some_and(|four| four.iter().all(u8::is_ascii_hexdigit)) {
                    return Err(self.damaged());
                }
                6
            }
            _ => return Err(self.damaged()),
        };
        self.at += width;
        Ok(())
    }

    /// A member's name with its colon; afterwards the scanner stands at the value.
    fn name(&mut self) -> Result<Text<'a>, ScanError> {
        let name = self.string()?;
        self.space();
        self.expect(b':')?;
        self.space();
        Ok(name)
    }

    fn digits(&mut self) -> usize {
        let start = self.at;
        while self.peek().is_some_and(|byte| byte.is_ascii_digit()) {
            self.at += 1;
        }
        self.at - start
    }

    pub(crate) fn number(&mut self) -> Result<Number<'a>, ScanError> {
        let start = self.at;
        self.take(b'-');
        let first = self.peek();
        let whole = self.digits();
        if whole == 0 || (whole > 1 && first == Some(b'0')) {
            return Err(self.damaged());
        }
        let mut integer = true;
        if self.take(b'.') {
            integer = false;
            if self.digits() == 0 {
                return Err(self.damaged());
            }
        }
        if self.take(b'e') || self.take(b'E') {
            integer = false;
            if !self.take(b'+') {
                self.take(b'-');
            }
            if self.digits() == 0 {
                return Err(self.damaged());
            }
        }
        if integer && whole > MAX_INTEGER_DIGITS {
            return Err(ScanError::LongInteger { at: start });
        }
        Ok(Number {
            raw: &self.bytes[start..self.at],
            integer,
        })
    }

    fn word(&mut self, word: &[u8]) -> Result<(), ScanError> {
        if self.bytes[self.at..].starts_with(word) {
            self.at += word.len();
            Ok(())
        } else {
            Err(self.damaged())
        }
    }

    /// Steps over one value of any kind. `outside` containers are open around it already.
    pub(crate) fn value(&mut self, outside: usize) -> Result<(), ScanError> {
        let mut is_object = [false; MAX_DEPTH];
        let mut open = 0;
        loop {
            // A value starts here.
            match self.peek() {
                Some(b'"') => {
                    self.string()?;
                }
                Some(b'-') if self.constants && self.bytes.get(self.at + 1) == Some(&b'I') => {
                    self.word(b"-Infinity")?;
                }
                Some(b'-' | b'0'..=b'9') => {
                    self.number()?;
                }
                Some(bracket @ (b'{' | b'[')) => {
                    if outside + open >= MAX_DEPTH {
                        return Err(ScanError::TooDeep);
                    }
                    let object = bracket == b'{';
                    is_object[open] = object;
                    open += 1;
                    self.at += 1;
                    self.space();
                    if self.peek() != Some(if object { b'}' } else { b']' }) {
                        if object {
                            self.name()?;
                        }
                        continue;
                    }
                    // Empty: the closing bracket is next and is taken below.
                }
                Some(b't') => self.word(b"true")?,
                Some(b'f') => self.word(b"false")?,
                Some(b'n') => self.word(b"null")?,
                Some(b'N') if self.constants => self.word(b"NaN")?,
                Some(b'I') if self.constants => self.word(b"Infinity")?,
                _ => return Err(self.damaged()),
            }
            // A value has ended here, and maybe the containers around it.
            loop {
                if open == 0 {
                    return Ok(());
                }
                self.space();
                let object = is_object[open - 1];
                if self.take(b',') {
                    self.space();
                    if object {
                        self.name()?;
                    }
                    break;
                }
                self.expect(if object { b'}' } else { b']' })?;
                open -= 1;
            }
        }
    }

    /// Walks an object. `member` gets each name while the scanner stands at the value, and must
    /// step over that value.
    pub(crate) fn members<E: From<ScanError>>(
        &mut self,
        mut member: impl FnMut(&mut Self, Text<'a>) -> Result<(), E>,
    ) -> Result<(), E> {
        self.expect(b'{')?;
        self.space();
        if self.take(b'}') {
            return Ok(());
        }
        loop {
            let name = self.name()?;
            member(self, name)?;
            self.space();
            if self.take(b'}') {
                return Ok(());
            }
            self.expect(b',')?;
            self.space();
        }
    }

    /// Walks an array. `element` is called at each value and must step over it.
    pub(crate) fn elements<E: From<ScanError>>(
        &mut self,
        mut element: impl FnMut(&mut Self) -> Result<(), E>,
    ) -> Result<(), E> {
        self.expect(b'[')?;
        self.space();
        if self.take(b']') {
            return Ok(());
        }
        loop {
            element(self)?;
            self.space();
            if self.take(b']') {
                return Ok(());
            }
            self.expect(b',')?;
            self.space();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn whole(document: &str) -> Result<(), ScanError> {
        let mut scanner = Scanner::new(document.as_bytes())?;
        scanner.space();
        scanner.value(0)?;
        scanner.end()
    }

    #[test]
    fn plain_run_stops_at_the_first_special_byte_wherever_it_is() {
        for special in [b'"', b'\\', 0x00, 0x1F, b'\n'] {
            for length in 0..40 {
                for at in 0..=length {
                    // 0x80 and 0xFF have the bit the word test looks at.
                    let mut bytes = [b'a', 0x80, 0xFF, b' ', b'!', b'#', b']', 0x7F]
                        .into_iter()
                        .cycle()
                        .take(length)
                        .collect::<Vec<_>>();
                    bytes.insert(at, special);
                    bytes.push(b'"');
                    assert_eq!(plain_run(&bytes), at, "{special} at {at} of {length}");
                }
            }
        }
        assert_eq!(plain_run(b""), 0);
        let letters = "\u{1F600} letters of many kinds: \u{e7}\u{11f}";
        assert_eq!(plain_run(letters.as_bytes()), letters.len());
    }

    #[test]
    fn valid_documents_pass() {
        for document in [
            "0",
            "-0",
            "0.5",
            "-12.25e+10",
            "1E5",
            "1e-5",
            "\"\"",
            "\"\\u00e9\\n\\/\"",
            "true",
            "false",
            "null",
            "NaN",
            "Infinity",
            "-Infinity",
            "[]",
            "{}",
            " [ ] ",
            "{ }",
            "[1,2 , 3]",
            "{\"a\":[{\"b\":{}},[]],\"c\":\"}\"}",
            "\t\r\n[[[]],{}]\n",
            "\"\\ud800\"", // half a pair is the decoder's business, not the scanner's
        ] {
            assert_eq!(whole(document), Ok(()), "{document}");
        }
    }

    #[test]
    fn damage_is_found_wherever_it_is() {
        for document in [
            "",
            " ",
            "01",
            "-",
            "1.",
            ".5",
            "1e",
            "1e+",
            "+1",
            "--1",
            "0x1",
            "1 2",
            "tru",
            "nul",
            "nan",
            "-Inf",
            "Infinit",
            "[",
            "]",
            "[1",
            "[1,",
            "[1,]",
            "[,1]",
            "[1 2]",
            "[1}",
            "{",
            "}",
            "{\"a\"",
            "{\"a\":",
            "{\"a\":1",
            "{\"a\":1,",
            "{\"a\":1,}",
            "{\"a\" 1}",
            "{a:1}",
            "{1:1}",
            "{\"a\":1]",
            "\"",
            "\"\\",
            "\"\\x\"",
            "\"\\u12g4\"",
            "\"\\u12\"",
            "\"\n\"",
            "\"a\u{0}b\"",
            "[]x",
            "{}{}",
            "'a'",
            "\u{a0}1",
            "[1]\u{0}",
        ] {
            assert!(
                matches!(whole(document), Err(ScanError::Damaged { .. })),
                "{document:?}"
            );
        }
    }

    #[test]
    fn nesting_is_limited_and_needs_no_stack() {
        for (open, close) in [("[", "]"), ("{\"a\":", "}")] {
            let nested = |n: usize| format!("{}1{}", open.repeat(n), close.repeat(n));
            assert_eq!(whole(&nested(MAX_DEPTH)), Ok(()));
            assert_eq!(whole(&nested(MAX_DEPTH + 1)), Err(ScanError::TooDeep));
        }
        assert_eq!(whole(&"[".repeat(1_000_000)), Err(ScanError::TooDeep));
    }

    #[test]
    fn long_integers_are_refused_and_long_fractions_are_not() {
        let digits = "7".repeat(MAX_INTEGER_DIGITS);
        assert_eq!(whole(&format!("-{digits}")), Ok(()));
        assert_eq!(
            whole(&format!("[{digits}7]")),
            Err(ScanError::LongInteger { at: 1 })
        );
        assert_eq!(whole(&format!("{digits}7.5")), Ok(()));
        assert_eq!(whole(&format!("0.{digits}7")), Ok(()));
    }

    #[test]
    fn encodings_other_than_plain_utf8_are_refused() {
        assert_eq!(
            Scanner::new(b"\xEF\xBB\xBF{}").err(),
            Some(ScanError::ByteOrderMark)
        );
        assert_eq!(Scanner::new(b"\"\xFF\"").err(), Some(ScanError::NotUtf8));
        assert_eq!(
            Scanner::new(b"\"\xED\xA0\x80\"").err(),
            Some(ScanError::NotUtf8)
        );
    }

    fn name_is(document: &str, name: &str) -> Result<bool, ScanError> {
        Scanner::new(document.as_bytes())?.string()?.is(name)
    }

    #[test]
    fn names_are_compared_with_their_escapes_resolved() {
        assert_eq!(name_is(r#""\u0075s\u0061ge""#, "usage"), Ok(true));
        assert_eq!(
            name_is(r#""\"\\\/\b\f\n\r\t""#, "\"\\/\u{8}\u{c}\n\r\t"),
            Ok(true)
        );
        assert_eq!(name_is(r#""\uD83D\ude00""#, "\u{1F600}"), Ok(true));
        assert_eq!(name_is(r#""\u00e9""#, "e"), Ok(false));
        assert_eq!(name_is(r#""usag""#, "usage"), Ok(false));
        for lone in [
            r#""\ud83d""#,
            r#""\ude00""#,
            r#""\ud83dx""#,
            r#""\ud83d\ud83d""#,
        ] {
            assert_eq!(
                name_is(lone, "x"),
                Err(ScanError::LoneSurrogate { at: 1 }),
                "{lone}"
            );
        }
    }

    #[test]
    fn the_three_constants_can_be_refused() {
        for word in ["NaN", "Infinity", "-Infinity"] {
            let mut scanner = Scanner::new(word.as_bytes()).unwrap().without_constants();
            assert_eq!(
                scanner.value(0),
                Err(ScanError::Damaged {
                    at: scanner.position()
                })
            );
        }
    }

    #[test]
    fn numbers_become_the_nearest_float() {
        for (text, bits) in [
            ("0", 0.0_f64.to_bits()),
            ("-0", 0.0_f64.to_bits()),
            ("-0.0", (-0.0_f64).to_bits()),
            ("-0e5", (-0.0_f64).to_bits()),
            ("1e999", f64::INFINITY.to_bits()),
            ("1e-999", 0.0_f64.to_bits()),
            ("0e999999999999", 0.0_f64.to_bits()),
            ("9007199254740993", 9007199254740992.0_f64.to_bits()),
            ("9007199254740995", 9007199254740996.0_f64.to_bits()),
            ("0.1", 0.1_f64.to_bits()),
        ] {
            let number = Scanner::new(text.as_bytes()).unwrap().number().unwrap();
            assert_eq!(number.nearest().to_bits(), bits, "{text}");
        }
    }

    #[test]
    fn an_index_is_an_integer_without_a_sign() {
        for (text, index) in [
            ("0", Some(0)),
            ("17", Some(17)),
            ("-0", None),
            ("-1", None),
            ("1.0", None),
            ("1e0", None),
            ("18446744073709551616", None),
        ] {
            let number = Scanner::new(text.as_bytes()).unwrap().number().unwrap();
            assert_eq!(number.as_index(), index, "{text}");
        }
    }
}
