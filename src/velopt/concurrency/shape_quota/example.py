"""An endless calendar gets its share and no more."""

from __future__ import annotations

from velopt.concurrency.shape_quota import ShapeQuota


def main() -> None:
    quota = ShapeQuota(per_shape=3, max_depth=6)
    months = [quota.admit(f"https://example.org/calendar/2030/{m}") for m in range(1, 13)]
    print(f"shape: {months[0].shape}")
    print(f"calendar pages admitted: {sum(v.allowed for v in months)} of {len(months)}")
    print(f"an article: {quota.admit('https://example.org/articles/how-to').allowed}")
    print(f"a looping path: {quota.admit('https://example.org/a/a/a/a').reason}")


if __name__ == "__main__":
    main()
