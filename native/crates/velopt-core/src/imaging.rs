//! Writing a PNG straight from raw 8 bit pixels.

use std::error::Error;
use std::fmt;
use std::io::{self, Write};

use flate2::write::ZlibEncoder;
use flate2::{Compression, Crc};

const SIGNATURE: [u8; 8] = *b"\x89PNG\r\n\x1a\n";
const LARGEST_SIDE: u32 = i32::MAX as u32;
/// A chunk of compressed data is closed when it has grown to this size.
const CHUNK: usize = 1 << 18;
/// Rows are gathered into blocks of about this size before they are compressed.
const BLOCK: usize = 1 << 16;

/// What the bytes of one pixel mean. Every channel has 8 bits.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Pixel {
    /// One grey value.
    Grey,
    /// Grey and alpha.
    GreyAlpha,
    /// Red, green, blue.
    Rgb,
    /// Red, green, blue, alpha.
    Rgba,
}

impl Pixel {
    /// Bytes of one pixel.
    pub const fn channels(self) -> usize {
        match self {
            Self::Grey => 1,
            Self::GreyAlpha => 2,
            Self::Rgb => 3,
            Self::Rgba => 4,
        }
    }

    const fn colour_type(self) -> u8 {
        match self {
            Self::Grey => 0,
            Self::Rgb => 2,
            Self::GreyAlpha => 4,
            Self::Rgba => 6,
        }
    }
}

/// How a row is changed before it is compressed.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum RowFilter {
    /// Not at all: best for text and flat areas.
    #[default]
    None,
    /// Each byte minus the byte above it: smaller files for photographs and gradients.
    Up,
}

/// Raw pixels, top row first.
#[derive(Debug, Clone, Copy)]
pub struct Image<'a> {
    /// `height` rows of `stride` bytes. The last row may come without its padding.
    pub pixels: &'a [u8],
    /// Pixels in a row.
    pub width: u32,
    /// Rows.
    pub height: u32,
    /// What a pixel's bytes mean.
    pub pixel: Pixel,
    /// Bytes from the start of one row to the next. `None`: the rows have no padding.
    pub stride: Option<usize>,
}

/// How to write the file.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PngOptions {
    /// 0 (stored) to 9 (smallest).
    pub level: u32,
    /// The filter for every row.
    pub row_filter: RowFilter,
    /// Refuse larger images before any work is done.
    pub max_pixels: u64,
}

impl Default for PngOptions {
    /// Level 1, no filter, at most 200 million pixels.
    fn default() -> Self {
        Self {
            level: 1,
            row_filter: RowFilter::None,
            max_pixels: 200_000_000,
        }
    }
}

/// Why no file was written.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[non_exhaustive]
pub enum PngError {
    /// A side is zero or longer than a PNG allows.
    Side {
        /// Pixels in a row.
        width: u32,
        /// Rows.
        height: u32,
    },
    /// More pixels than [`PngOptions::max_pixels`].
    TooManyPixels {
        /// How many there are.
        pixels: u64,
    },
    /// The level is above 9.
    Level {
        /// What was asked for.
        level: u32,
    },
    /// The stride is shorter than a row.
    Stride {
        /// Bytes a row needs.
        row: usize,
        /// Bytes it was given.
        stride: usize,
    },
    /// The buffer does not hold this image.
    Length {
        /// Bytes without the last row's padding.
        shortest: usize,
        /// Bytes with it.
        longest: usize,
        /// Bytes there are.
        got: usize,
    },
    /// The size of the image does not fit this machine's addresses.
    TooLarge,
    /// The compressor failed.
    Compressor,
}

impl fmt::Display for PngError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Side { width, height } => write!(f, "a PNG cannot be {width} x {height}"),
            Self::TooManyPixels { pixels } => write!(f, "{pixels} pixels are more than allowed"),
            Self::Level { level } => write!(f, "level {level} is not between 0 and 9"),
            Self::Stride { row, stride } => {
                write!(f, "a row needs {row} bytes, the stride is {stride}")
            }
            Self::Length {
                shortest,
                longest,
                got,
            } => write!(f, "expected {shortest} to {longest} bytes, got {got}"),
            Self::TooLarge => write!(f, "the image is too large for this machine"),
            Self::Compressor => write!(f, "the compressor failed"),
        }
    }
}

impl Error for PngError {}

/// The file so far. While `IDAT` is open, whatever is written to it is compressed data.
struct File {
    bytes: Vec<u8>,
    /// Where the open chunk's body starts.
    body: usize,
}

impl File {
    fn open(&mut self, kind: &[u8; 4]) {
        self.bytes.extend_from_slice(&[0; 4]);
        self.bytes.extend_from_slice(kind);
        self.body = self.bytes.len();
    }

    /// Fills in the length and adds the checksum of kind and body.
    fn close(&mut self) {
        // A body never grows much beyond CHUNK.
        let length = (self.bytes.len() - self.body) as u32;
        self.bytes[self.body - 8..self.body - 4].copy_from_slice(&length.to_be_bytes());
        let mut checksum = Crc::new();
        checksum.update(&self.bytes[self.body - 4..]);
        self.bytes.extend_from_slice(&checksum.sum().to_be_bytes());
    }

    fn chunk(&mut self, kind: &[u8; 4], body: &[u8]) {
        self.open(kind);
        self.bytes.extend_from_slice(body);
        self.close();
    }
}

impl Write for File {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        if self.bytes.len() - self.body >= CHUNK {
            self.close();
            self.open(b"IDAT");
        }
        self.bytes.extend_from_slice(data);
        Ok(data.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

/// Encodes an image as a PNG file.
///
/// The file holds the pixels and nothing else: no resolution, colour profile or text. Its pixels
/// are those of any other encoder's file; its bytes are not, because each compressor makes its own
/// choices.
///
/// ```
/// use velopt_core::imaging::{Image, Pixel, PngOptions, encode_png};
///
/// let pixels = [255, 0, 0, 0, 0, 255]; // one red and one blue pixel
/// let image = Image { pixels: &pixels, width: 2, height: 1, pixel: Pixel::Rgb, stride: None };
/// let file = encode_png(&image, &PngOptions::default())?;
/// assert!(file.starts_with(b"\x89PNG"));
/// # Ok::<(), velopt_core::imaging::PngError>(())
/// ```
pub fn encode_png(image: &Image<'_>, options: &PngOptions) -> Result<Vec<u8>, PngError> {
    let Image { width, height, .. } = *image;
    if options.level > 9 {
        return Err(PngError::Level {
            level: options.level,
        });
    }
    if !(1..=LARGEST_SIDE).contains(&width) || !(1..=LARGEST_SIDE).contains(&height) {
        return Err(PngError::Side { width, height });
    }
    let pixels = u64::from(width) * u64::from(height);
    if pixels > options.max_pixels {
        return Err(PngError::TooManyPixels { pixels });
    }
    let (row, stride) = check_buffer(image)?;

    let mut header = [0; 13];
    header[..4].copy_from_slice(&width.to_be_bytes());
    header[4..8].copy_from_slice(&height.to_be_bytes());
    header[8] = 8;
    header[9] = image.pixel.colour_type();
    let mut file = File {
        bytes: SIGNATURE.to_vec(),
        body: 0,
    };
    file.chunk(b"IHDR", &header);
    file.open(b"IDAT");
    let mut file =
        compress(file, image.pixels, row, stride, options).map_err(|_| PngError::Compressor)?;
    file.close();
    file.chunk(b"IEND", b"");
    Ok(file.bytes)
}

/// Bytes of a row without and with padding, if the buffer holds the rows.
fn check_buffer(image: &Image<'_>) -> Result<(usize, usize), PngError> {
    let width = usize::try_from(image.width).map_err(|_| PngError::TooLarge)?;
    let height = usize::try_from(image.height).map_err(|_| PngError::TooLarge)?;
    let row = width
        .checked_mul(image.pixel.channels())
        .ok_or(PngError::TooLarge)?;
    let stride = image.stride.unwrap_or(row);
    if stride < row {
        return Err(PngError::Stride { row, stride });
    }
    let longest = stride.checked_mul(height).ok_or(PngError::TooLarge)?;
    let shortest = longest - (stride - row);
    let got = image.pixels.len();
    if !(shortest..=longest).contains(&got) {
        return Err(PngError::Length {
            shortest,
            longest,
            got,
        });
    }
    Ok((row, stride))
}

fn compress(
    file: File,
    pixels: &[u8],
    row: usize,
    stride: usize,
    options: &PngOptions,
) -> io::Result<File> {
    let mut encoder = ZlibEncoder::new(file, Compression::new(options.level));
    let mut block = Vec::with_capacity(BLOCK.min(pixels.len()) + row + 1);
    let mut above: Option<&[u8]> = None;
    for line in pixels.chunks(stride) {
        let here = &line[..row];
        match (options.row_filter, above) {
            (RowFilter::None, _) => {
                block.push(0);
                block.extend_from_slice(here);
            }
            // Above the first row there are zeros.
            (RowFilter::Up, None) => {
                block.push(2);
                block.extend_from_slice(here);
            }
            (RowFilter::Up, Some(above)) => {
                block.push(2);
                block.extend(here.iter().zip(above).map(|(a, b)| a.wrapping_sub(*b)));
            }
        }
        above = Some(here);
        if block.len() >= BLOCK {
            encoder.write_all(&block)?;
            block.clear();
        }
    }
    encoder.write_all(&block)?;
    encoder.finish()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn grey(pixels: &[u8], width: u32, height: u32) -> Image<'_> {
        Image {
            pixels,
            width,
            height,
            pixel: Pixel::Grey,
            stride: None,
        }
    }

    fn refusal(image: Image<'_>, options: PngOptions) -> PngError {
        encode_png(&image, &options).unwrap_err()
    }

    #[test]
    fn the_smallest_file_is_laid_out_as_the_standard_says() {
        let file = encode_png(&grey(&[7], 1, 1), &PngOptions::default()).unwrap();
        assert_eq!(&file[..8], &SIGNATURE);
        assert_eq!(&file[8..16], b"\0\0\0\x0DIHDR");
        assert_eq!(&file[16..29], &[0, 0, 0, 1, 0, 0, 0, 1, 8, 0, 0, 0, 0]);
        // The end marker is the same in every PNG, checksum included.
        assert!(file.ends_with(b"\0\0\0\0IEND\xAE\x42\x60\x82"));
    }

    #[test]
    fn a_wrong_description_is_refused() {
        let options = PngOptions::default();
        assert_eq!(
            refusal(grey(&[], 0, 1), options),
            PngError::Side {
                width: 0,
                height: 1
            }
        );
        assert_eq!(
            refusal(grey(&[], 1, 1 << 31), options),
            PngError::Side {
                width: 1,
                height: 1 << 31
            }
        );
        assert_eq!(
            refusal(grey(&[], LARGEST_SIDE, LARGEST_SIDE), options),
            PngError::TooManyPixels {
                pixels: u64::from(LARGEST_SIDE).pow(2)
            }
        );
        for got in [3, 5] {
            let (shortest, longest) = (4, 4);
            assert_eq!(
                refusal(grey(&vec![0; got], 2, 2), options),
                PngError::Length {
                    shortest,
                    longest,
                    got
                }
            );
        }
        let narrow = Image {
            stride: Some(1),
            ..grey(&[0; 4], 2, 2)
        };
        assert_eq!(
            refusal(narrow, options),
            PngError::Stride { row: 2, stride: 1 }
        );
        let wide = Image {
            stride: Some(usize::MAX),
            ..grey(&[0; 4], 2, 2)
        };
        assert_eq!(refusal(wide, options), PngError::TooLarge);
        let level = PngOptions {
            level: 10,
            ..options
        };
        assert_eq!(
            refusal(grey(&[0], 1, 1), level),
            PngError::Level { level: 10 }
        );
    }

    #[test]
    fn padding_may_be_there_or_not_after_the_last_row() {
        let with = Image {
            stride: Some(5),
            ..grey(b"abc..def..", 3, 2)
        };
        let without = Image {
            stride: Some(5),
            ..grey(b"abc..def", 3, 2)
        };
        let tight = grey(b"abcdef", 3, 2);
        let options = PngOptions::default();
        let expected = encode_png(&tight, &options);
        assert!(expected.is_ok());
        assert_eq!(encode_png(&with, &options), expected);
        assert_eq!(encode_png(&without, &options), expected);
    }
}
