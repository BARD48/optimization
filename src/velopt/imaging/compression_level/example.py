"""Try four levels on a few rows of three kinds of page and show what is picked."""

from __future__ import annotations

from velopt.bench.data import raw_image
from velopt.imaging.compression_level import Trial, choose_level, pick_level, sample_rows


def main() -> None:
    for kind in ("text", "scan", "photo"):
        page = raw_image(kind, 320, 240)
        sample = sample_rows(page.pixels, page.stride, page.height)
        level = choose_level(sample)
        print(f"{kind:5}: tried {len(sample):,} of {len(page.pixels):,} bytes, level {level}")

    trials = [Trial(1, 5_000, 0.001), Trial(6, 3_000, 0.002), Trial(9, 2_900, 0.050)]
    print("given trials:", *trials, sep="\n  ")
    print("a second must save 1,000,000 bytes:", pick_level(trials, worth=1_000_000))
    print("a second must save 1,000 bytes:    ", pick_level(trials, worth=1_000))


if __name__ == "__main__":
    main()
