//! The PNG files, read back by a decoder of this test's own.

mod common;

use std::io::Read;

use common::Random;
use flate2::Crc;
use flate2::read::ZlibDecoder;
use velopt_core::imaging::{Image, Pixel, PngOptions, RowFilter, encode_png};

const PIXELS: [Pixel; 4] = [Pixel::Grey, Pixel::GreyAlpha, Pixel::Rgb, Pixel::Rgba];

struct Decoded {
    width: u32,
    height: u32,
    colour_type: u8,
    pixels: Vec<u8>,
    data_chunks: usize,
}

fn number(bytes: &[u8]) -> u32 {
    u32::from_be_bytes(bytes.try_into().unwrap())
}

/// Walks the chunks as the standard describes them and undoes the two filters.
fn decode(file: &[u8]) -> Decoded {
    let mut rest = file.strip_prefix(b"\x89PNG\r\n\x1a\n").unwrap();
    let (mut header, mut data, mut data_chunks) = (Vec::new(), Vec::new(), 0);
    let mut kinds = Vec::new();
    while !rest.is_empty() {
        let length = number(&rest[..4]) as usize;
        let (kind, body) = (&rest[4..8], &rest[8..8 + length]);
        let mut checksum = Crc::new();
        checksum.update(&rest[4..8 + length]);
        assert_eq!(number(&rest[8 + length..12 + length]), checksum.sum());
        match kind {
            b"IHDR" => header = body.to_vec(),
            b"IDAT" => {
                data.extend_from_slice(body);
                data_chunks += 1;
            }
            b"IEND" => assert!(body.is_empty()),
            other => panic!("unexpected chunk {other:?}"),
        }
        kinds.push(kind.to_vec());
        rest = &rest[12 + length..];
    }
    assert_eq!(kinds.first().unwrap(), b"IHDR");
    assert_eq!(kinds.last().unwrap(), b"IEND");
    let (width, height) = (number(&header[..4]), number(&header[4..8]));
    let (depth, colour_type) = (header[8], header[9]);
    assert_eq!((depth, &header[10..]), (8, &[0, 0, 0][..]));
    let row = width as usize * [1, 0, 3, 0, 2, 0, 4][usize::from(colour_type)];

    let mut raw = Vec::new();
    ZlibDecoder::new(&data[..]).read_to_end(&mut raw).unwrap();
    assert_eq!(raw.len(), height as usize * (row + 1));
    let mut pixels: Vec<u8> = Vec::with_capacity(raw.len());
    for line in raw.chunks_exact(row + 1) {
        let start = pixels.len();
        for (at, &byte) in line[1..].iter().enumerate() {
            let above = match line[0] {
                2 if start > 0 => pixels[start - row + at],
                0 | 2 => 0,
                other => panic!("unexpected filter {other}"),
            };
            pixels.push(byte.wrapping_add(above));
        }
    }
    Decoded {
        width,
        height,
        colour_type,
        pixels,
        data_chunks,
    }
}

#[test]
fn every_pixel_comes_back() {
    let mut random = Random::new(1);
    for (pixel, colour_type) in PIXELS.into_iter().zip([0, 4, 2, 6]) {
        for (width, height) in [(1, 1), (1, 9), (7, 1), (13, 11), (120, 35)] {
            for padding in [0, 3] {
                for row_filter in [RowFilter::None, RowFilter::Up] {
                    for level in [0, 1, 6, 9] {
                        let row = width as usize * pixel.channels();
                        let stride = row + padding;
                        let buffer: Vec<u8> = (0..stride * height as usize)
                            .map(|at| (at / 5) as u8 ^ (random.bits() as u8 & 3))
                            .collect();
                        let image = Image {
                            pixels: &buffer,
                            width,
                            height,
                            pixel,
                            stride: Some(stride),
                        };
                        let options = PngOptions {
                            level,
                            row_filter,
                            ..PngOptions::default()
                        };
                        let decoded = decode(&encode_png(&image, &options).unwrap());
                        let expected: Vec<u8> = buffer
                            .chunks(stride)
                            .flat_map(|line| &line[..row])
                            .copied()
                            .collect();
                        assert_eq!((decoded.width, decoded.height), (width, height));
                        assert_eq!(decoded.colour_type, colour_type);
                        assert!(
                            decoded.pixels == expected,
                            "{pixel:?} {width} {height} {level}"
                        );
                    }
                }
            }
        }
    }
}

#[test]
fn a_long_stream_is_cut_into_several_chunks() {
    let mut random = Random::new(2);
    let pixels: Vec<u8> = (0..1000 * 700).map(|_| random.bits() as u8).collect();
    let image = Image {
        pixels: &pixels,
        width: 1000,
        height: 700,
        pixel: Pixel::Grey,
        stride: None,
    };
    let decoded = decode(&encode_png(&image, &PngOptions::default()).unwrap());
    assert!(decoded.data_chunks > 1);
    assert!(decoded.pixels == pixels);
}

#[test]
fn the_up_filter_helps_where_rows_resemble_each_other() {
    let pixels: Vec<u8> = (0..200 * 200)
        .map(|at| ((at % 200 + at / 200) / 2) as u8)
        .collect();
    let image = Image {
        pixels: &pixels,
        width: 200,
        height: 200,
        pixel: Pixel::Grey,
        stride: None,
    };
    let size = |row_filter| {
        let options = PngOptions {
            row_filter,
            ..PngOptions::default()
        };
        encode_png(&image, &options).unwrap().len()
    };
    assert!(size(RowFilter::Up) < size(RowFilter::None));
}
