# Image size before decoding

`imaging.check_before_decode`

## Problem

A file of a few kilobytes can decode to gigabytes of pixels. If the program opens and decodes an
upload and looks at the size afterwards, the memory has already been spent when it says no.

## When to use it

- Images come from outside: uploads, attachments, pictures inside other documents.
- The size is needed before anything else: to refuse, to choose a queue, to reserve memory.
- The check should run where no imaging library is loaded.

## Approach

Read width and height from the header bytes, compare, and only then decode.

## Baseline implementation

[baseline.py](baseline.py) opens the image, loads its pixels and then compares. It also has the
better habit with the same library: compare after `open`, which reads the header, and before `load`.

## Optimized implementation

[optimized.py](optimized.py) reads the three formats itself:

- **PNG**: the header chunk must come first, have the right length and a correct checksum.
- **JPEG**: walks from marker to marker, skipping each segment by its length, so a preview picture
  inside the metadata is not mistaken for the image. The size may be stated only once.
- **GIF**: the canvas, enlarged by any frame that reaches beyond it. A tiny canvas with a huge frame
  is an old trick.

Everything that is damaged, cut off or of zero size is refused, not guessed.

## Usage

```python
from velopt.imaging import ImageHeaderError, ImageTooLarge, check_image

upload = b"GIF89a" + (640).to_bytes(2, "little") + (480).to_bytes(2, "little") + bytes(3)
try:
    check_image(upload, max_pixels=50_000_000)
except ImageTooLarge as error:
    print("refused:", error)
except ImageHeaderError as error:
    print("not usable:", error)  # this upload ends before its first frame
```

`image_size(data)` returns the format and the size without a limit. `max_side` also stops long, thin
images.

## Benchmark

```bash
velopt bench imaging.check_before_decode --quick
```

Five files, two of them too large, go through each check. All variants must accept and refuse the
same files and report the same sizes.

## Time complexity

PNG: O(1). JPEG: O(number of segments before the pixels). GIF: O(file size / block size), because
frames stand between the data blocks. The baseline is O(width × height) for every file.

## Space complexity

O(1). The baseline holds all pixels.

## Trade-offs

- If Pillow is a dependency anyway, comparing after `Image.open` and before `load` avoids the
  decoding just as well. For a long GIF that is the cheaper way too: this module walks over every
  block of the file to see all the frames. What it adds is the check without the library, and a
  size that counts every frame, not only the first.
- Three formats only. Whatever else you accept needs its own check.

## Limitations

- It reads headers. An accepted image can still be damaged further on; the decoder will say so.
- The size is the stored one: a rotation noted in the metadata is not applied.
- Frames of an animated GIF are not added up. Limit their number where you decode them.
- A JPEG that states its height only after the pixel data is valid but refused.
- `ImageHeaderError` and `ImageTooLarge` are both `ValueError`. No state: safe in any thread.

## Tests

`tests/imaging/check_before_decode` compares with an imaging library on generated files of many
sizes and kinds, among them progressive JPEGs with several segments and an embedded preview; cuts
every header at every byte; and covers wrong checksums, repeated sizes, oversized GIF frames,
limits hit exactly, and random bytes.
