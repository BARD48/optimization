"""New rules arrive: the asked decision is redone first, the strict one is never served old."""

from __future__ import annotations

from velopt.caching.redo_within_budget import RuleRefresh


def main() -> None:
    now = [0.0]
    refresh: RuleRefresh[str, str] = RuleRefresh(
        lambda key, version: f"{key} under rules {version}",
        budget=1,
        period=60,
        strict=lambda value: value.startswith("payment"),
        clock=lambda: now[0],
    )
    for key in ("upload", "search", "payment"):
        refresh.get(key)
    refresh.set_version(2)
    print(refresh.get("search").value)
    while refresh.counts()[1]:
        refresh.redo()
        current, old = refresh.counts()
        print(f"minute {now[0] / 60:.0f}: {current} current, {old} old")
        now[0] += 60


if __name__ == "__main__":
    main()
