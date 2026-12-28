//! Draws a gradient and writes it as a PNG, if a file name is given.

use std::error::Error;
use std::path::PathBuf;

use velopt::imaging::{Image, Pixel, PngOptions, RowFilter, encode_png};

fn main() -> Result<(), Box<dyn Error>> {
    let (width, height) = (320_u32, 200_u32);
    let pixels: Vec<u8> = (0..height)
        .flat_map(|y| (0..width).map(move |x| (x, y)))
        .flat_map(|(x, y)| [(x * 255 / width) as u8, (y * 255 / height) as u8, 128])
        .collect();
    let image = Image {
        pixels: &pixels,
        width,
        height,
        pixel: Pixel::Rgb,
        stride: None,
    };
    println!("{width} x {height} pixels, {} bytes", pixels.len());
    let mut smallest: Option<Vec<u8>> = None;
    for row_filter in [RowFilter::None, RowFilter::Up] {
        let options = PngOptions {
            row_filter,
            ..PngOptions::default()
        };
        let file = encode_png(&image, &options)?;
        println!("filter {row_filter:?}: {} bytes", file.len());
        if smallest.as_ref().is_none_or(|best| file.len() < best.len()) {
            smallest = Some(file);
        }
    }
    if let (Some(name), Some(file)) = (std::env::args_os().nth(1).map(PathBuf::from), smallest) {
        std::fs::write(&name, file)?;
        println!("written to {}", name.display());
    }
    Ok(())
}
