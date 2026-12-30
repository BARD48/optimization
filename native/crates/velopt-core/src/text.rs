//! Finding many known words in one long text.

use std::error::Error;
use std::fmt;

/// Why a scanner was not built.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[non_exhaustive]
pub enum WordError {
    /// The word is empty or holds something other than ASCII letters, digits and `_`.
    NotAWord {
        /// Its place in the list.
        number: usize,
    },
    /// The word is the same as an earlier one, by the rules of this scanner.
    Repeated {
        /// Its place in the list.
        number: usize,
    },
    /// More words than the scanner can number.
    TooManyWords,
}

impl fmt::Display for WordError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotAWord { number } => write!(f, "word {number} is not one ASCII word"),
            Self::Repeated { number } => write!(f, "word {number} is there already"),
            Self::TooManyWords => write!(f, "too many words"),
        }
    }
}

impl Error for WordError {}

/// The text holds a character outside ASCII, so byte positions are not character positions.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct NotAscii;

impl fmt::Display for NotAscii {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "the text is not ASCII")
    }
}

impl Error for NotAscii {}

/// A known word in a text: `text[start..end]` is the word with this number.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Found {
    /// Its first byte.
    pub start: usize,
    /// The byte after its last.
    pub end: usize,
    /// Its place in the list the scanner was built from.
    pub number: usize,
}

/// Finds whole words of a fixed list in ASCII text, in one pass over the text.
///
/// A word is the longest run of ASCII letters, digits and `_`. A listed word inside a longer one is
/// not found, so two finds never overlap.
///
/// ```
/// use velopt_core::text::WordScanner;
///
/// let scanner = WordScanner::new(&["red", "blue"], true)?;
/// let found = scanner.find("Blue, not reddish; RED.")?;
/// let numbers: Vec<_> = found.iter().map(|word| (word.start, word.end, word.number)).collect();
/// assert_eq!(numbers, [(0, 4, 1), (19, 22, 0)]);
/// # Ok::<(), Box<dyn std::error::Error>>(())
/// ```
#[derive(Debug, Clone)]
pub struct WordScanner {
    /// What each byte counts as: zero for a byte no word holds, else the byte to compare.
    letters: [u8; 256],
    /// All words, letters replaced, one after the other; `ends[n]` is where word `n` ends.
    joined: Vec<u8>,
    ends: Vec<usize>,
    /// A hash table with open addressing: the number of a word plus one, or zero.
    slots: Vec<u32>,
    longest: usize,
}

const HASH_START: u64 = 0xCBF2_9CE4_8422_2325;

/// One step of FNV-1a.
fn hashed(hash: u64, letter: u8) -> u64 {
    (hash ^ u64::from(letter)).wrapping_mul(0x0000_0100_0000_01B3)
}

impl WordScanner {
    /// Prepares a list of words. With `ignore_case`, `A` to `Z` count as `a` to `z`.
    pub fn new<W: AsRef<str>>(words: &[W], ignore_case: bool) -> Result<Self, WordError> {
        if words.len() >= (u32::MAX / 4) as usize {
            return Err(WordError::TooManyWords);
        }
        let mut letters = [0; 256];
        for byte in (b'0'..=b'9')
            .chain(b'A'..=b'Z')
            .chain(b'a'..=b'z')
            .chain(*b"_")
        {
            letters[usize::from(byte)] = if ignore_case {
                byte.to_ascii_lowercase()
            } else {
                byte
            };
        }
        let mut scanner = Self {
            letters,
            joined: Vec::new(),
            ends: Vec::with_capacity(words.len()),
            // At most half full, so a search always meets an empty slot.
            slots: vec![0; (words.len() * 2).next_power_of_two().max(2)],
            longest: 0,
        };
        for (number, word) in words.iter().enumerate() {
            scanner.add(number, word.as_ref().as_bytes())?;
        }
        Ok(scanner)
    }

    fn add(&mut self, number: usize, word: &[u8]) -> Result<(), WordError> {
        let mut hash = HASH_START;
        let start = self.joined.len();
        for &byte in word {
            let letter = self.letters[usize::from(byte)];
            if letter == 0 {
                return Err(WordError::NotAWord { number });
            }
            hash = hashed(hash, letter);
            self.joined.push(letter);
        }
        if word.is_empty() {
            return Err(WordError::NotAWord { number });
        }
        match self.look_up(hash, word) {
            Ok(_) => return Err(WordError::Repeated { number }),
            Err(free) => self.slots[free] = number as u32 + 1,
        }
        self.ends.push(self.joined.len());
        self.longest = self.longest.max(self.joined.len() - start);
        Ok(())
    }

    /// The number of a word, or the free slot where it would be. `word` as it stands in the text.
    fn look_up(&self, hash: u64, word: &[u8]) -> Result<usize, usize> {
        let mask = self.slots.len() - 1;
        // The high half has seen every letter; the low bits of FNV alone mix less well.
        let mut slot = (hash ^ (hash >> 32)) as usize & mask;
        loop {
            let Some(number) = (self.slots[slot] as usize).checked_sub(1) else {
                return Err(slot);
            };
            let start = if number == 0 {
                0
            } else {
                self.ends[number - 1]
            };
            let known = &self.joined[start..self.ends[number]];
            let same = |(&byte, &letter): (&u8, &u8)| self.letters[usize::from(byte)] == letter;
            if known.len() == word.len() && word.iter().zip(known).all(same) {
                return Ok(number);
            }
            slot = (slot + 1) & mask;
        }
    }

    /// Every known word of the text, from left to right, or an error if the text is not ASCII.
    pub fn find(&self, text: &str) -> Result<Vec<Found>, NotAscii> {
        if !text.is_ascii() {
            return Err(NotAscii);
        }
        let bytes = text.as_bytes();
        let mut found = Vec::new();
        let mut at = 0;
        while at < bytes.len() {
            let start = at;
            let mut hash = HASH_START;
            while let Some(&byte) = bytes.get(at) {
                let letter = self.letters[usize::from(byte)];
                if letter == 0 {
                    break;
                }
                hash = hashed(hash, letter);
                at += 1;
            }
            if at > start && at - start <= self.longest {
                if let Ok(number) = self.look_up(hash, &bytes[start..at]) {
                    found.push(Found {
                        start,
                        end: at,
                        number,
                    });
                }
            }
            // The byte that ended the word belongs to none.
            at += 1;
        }
        Ok(found)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn find(words: &[&str], ignore_case: bool, text: &str) -> Vec<(usize, usize, usize)> {
        let scanner = WordScanner::new(words, ignore_case).unwrap();
        let found = scanner.find(text).unwrap();
        found.iter().map(|f| (f.start, f.end, f.number)).collect()
    }

    #[test]
    fn whole_words_only() {
        let words = ["a", "ab", "b_1", "9"];
        assert_eq!(find(&words, false, "a"), [(0, 1, 0)]);
        assert_eq!(
            find(&words, false, "ab a,abc;b_1-9 99 b_"),
            [(0, 2, 1), (3, 4, 0), (9, 12, 2), (13, 14, 3)]
        );
        assert!(find(&words, false, "").is_empty());
        assert!(find(&words, false, " .\0\u{7f}").is_empty());
        assert!(find(&[], false, "a b").is_empty());
    }

    #[test]
    fn case_counts_unless_told_otherwise() {
        assert_eq!(
            find(&["Ab", "aB"], false, "Ab aB ab"),
            [(0, 2, 0), (3, 5, 1)]
        );
        assert_eq!(
            find(&["Ab"], true, "Ab aB ab"),
            [(0, 2, 0), (3, 5, 0), (6, 8, 0)]
        );
        // The letters next to the alphabet in ASCII are not touched.
        assert_eq!(find(&["_"], true, "_ @ [ ` {"), [(0, 1, 0)]);
    }

    #[test]
    fn many_words_are_told_apart() {
        let words: Vec<String> = (0..5000).map(|n| format!("w{n}")).collect();
        let scanner = WordScanner::new(&words, false).unwrap();
        let found = scanner.find(&words.join(" ")).unwrap();
        assert!(found.iter().map(|f| f.number).eq(0..5000));
        assert!(scanner.find("w5000 w-1 W1 w01").unwrap().is_empty());
    }

    #[test]
    fn unusable_lists_and_texts_are_refused() {
        let refused = |words: &[&str], ignore_case| WordScanner::new(words, ignore_case).err();
        assert_eq!(
            refused(&["a", ""], false),
            Some(WordError::NotAWord { number: 1 })
        );
        assert_eq!(
            refused(&["a b"], false),
            Some(WordError::NotAWord { number: 0 })
        );
        assert_eq!(
            refused(&["\u{e7}a"], false),
            Some(WordError::NotAWord { number: 0 })
        );
        assert_eq!(
            refused(&["a", "b", "a"], false),
            Some(WordError::Repeated { number: 2 })
        );
        assert_eq!(
            refused(&["a", "A"], true),
            Some(WordError::Repeated { number: 1 })
        );
        assert_eq!(refused(&["a", "A"], false), None);
        let scanner = WordScanner::new(&["a"], false).unwrap();
        assert_eq!(scanner.find("a \u{e7}"), Err(NotAscii));
    }
}
