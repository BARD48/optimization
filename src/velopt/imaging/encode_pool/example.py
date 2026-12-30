"""Encode the same pages three ways; compare the files and the raw images held at once."""

from __future__ import annotations

from velopt.imaging.encode_pool.benchmark import LIMIT, SUITE, WORKERS


def main() -> None:
    pages = SUITE.datasets["medium"]()
    raw = sum(len(page.pixels) for page in pages)
    print(f"{len(pages)} pages, {raw:,} bytes of raw pixels, {WORKERS} encoders, limit {LIMIT}")
    expected = None
    for variant in SUITE.variants:
        result = variant.run(pages)
        expected = expected or result
        print(
            f"{variant.name:21} at most {result.peak_raw_images:>2} raw images at once,"
            f" same files in the same order: {result.files == expected.files}"
        )


if __name__ == "__main__":
    main()
