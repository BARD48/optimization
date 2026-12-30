"""A report is read every morning at eight. How much is it worth to a store over the day?"""

from __future__ import annotations

from velopt.caching.seasonal_retention import SeasonalCounts, baseline


def main() -> None:
    hour = 0.0
    counts: SeasonalCounts[str] = SeasonalCounts(24, lambda now: int(now) % 24, clock=lambda: hour)
    last_used = {}
    for day in range(7):
        for of_day in range(24):
            hour = day * 24 + of_day
            names = ["news", f"note {hour}"] + ["report"] * (of_day == 8)
            for name in names:
                counts.used(name)
                last_used[name] = hour
    print("hour  priority of the report  its place among the notes: by decay  with the season")
    for of_day in (0, 4, 6, 7, 8):
        hour = 7 * 24 + of_day
        decay = baseline.ranked_by_decay(last_used, hour, half_life=2).index("report") + 1
        season = counts.ranked(last_used, half_life=2).index("report") + 1
        print(f"{of_day:4}  {counts.priority('report'):22.2f}  {decay:36}  {season:15}")


if __name__ == "__main__":
    main()
