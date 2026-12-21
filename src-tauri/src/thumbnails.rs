use anyhow::{ensure, Result};
use image::{DynamicImage, ImageDecoder, ImageFormat, ImageReader};
use std::{
    fs::File,
    io::{BufReader, Cursor, Read},
    path::Path,
};

const MAX_BYTES: u64 = 100 * 1024 * 1024;
const MAX_PIXELS: u64 = 50_000_000;
pub fn thumbnail(path: &Path, detail: bool) -> Result<Vec<u8>> {
    let ext = path
        .extension()
        .unwrap_or_default()
        .to_string_lossy()
        .to_lowercase();
    ensure!(matches!(
        ext.as_str(),
        "jpg" | "jpeg" | "jfif" | "png" | "bmp" | "gif" | "tiff" | "tif" | "webp" | "ico" | "avif"
    ));
    let file = File::open(path)?;
    ensure!(file.metadata()?.len() <= MAX_BYTES);
    // AVIF is decoded by WebView2. Check all spatial extent boxes first.
    if ext == "avif" {
        let mut bytes = Vec::new();
        file.take(MAX_BYTES + 1).read_to_end(&mut bytes)?;
        ensure!(
            bytes.len() <= MAX_BYTES as usize
                && bytes.get(4..8) == Some(b"ftyp")
                && matches!(bytes.get(8..12), Some(b"avif" | b"avis"))
        );
        let mut checked = false;
        for b in bytes.windows(16).filter(|b| b.starts_with(b"ispe")) {
            let w = u32::from_be_bytes(b[8..12].try_into()?);
            let h = u32::from_be_bytes(b[12..16].try_into()?);
            ensure!(w as u64 * h as u64 <= MAX_PIXELS);
            checked = true;
        }
        ensure!(checked);
        return Ok(bytes);
    }
    let reader = ImageReader::new(BufReader::new(file)).with_guessed_format()?;
    let mut decoder = reader.into_decoder()?;
    let (w, h) = decoder.dimensions();
    ensure!(w as u64 * h as u64 <= MAX_PIXELS && decoder.total_bytes() <= 400_000_000);
    let orientation = decoder
        .orientation()
        .unwrap_or(image::metadata::Orientation::NoTransforms);
    let side = if detail { 384 } else { 160 };
    let image = DynamicImage::from_decoder(decoder)?;
    let mut small = if w > side || h > side {
        image.thumbnail(side, side)
    } else {
        image
    };
    small.apply_orientation(orientation);
    let mut bytes = Cursor::new(Vec::new());
    small.write_to(&mut bytes, ImageFormat::Png)?;
    Ok(bytes.into_inner())
}
