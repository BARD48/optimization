"""A day of samples, one a second, with one short peak in the morning."""

from __future__ import annotations

from velopt.measurement.ring_samples import RingSampler, baseline


def main() -> None:
    ring, growing = RingSampler(lambda: None, capacity=300, fold=20), baseline.ListSampler(float)
    for second in range(86_400):
        value = 100 + second % 7 + (900 if second == 30_000 else 0)
        ring.add(second, value)
        growing.add(second, value)
    rows = [ring.history(level) for level in range(3)]
    print(f"samples taken: {len(growing.samples):,}; the list keeps all of them")
    print(f"the rings keep {sum(map(len, rows)):,} rows")
    for level, name in enumerate(("each sample", "20 seconds a row", "400 seconds a row")):
        back = (86_400 - rows[level][0].at) / 3600
        print(f"  {name:<18} {back:>5.1f} hours back")
    peak = max(rows[2], key=lambda row: row.high)
    print(f"the peak is still there: {peak.high:.0f}, between {peak.at:,.0f} s and 400 s later")


if __name__ == "__main__":
    main()
