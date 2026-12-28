"""A nightly backup stops running. No error is reported, and still somebody is told."""

from __future__ import annotations

from velopt.reliability.dead_man_switch import ExpectedSigns

HOUR = 3600.0


def main() -> None:
    now = [0.0]  # a clock that this example moves by hand
    signs = ExpectedSigns(
        lambda event: print(f"  day {now[0] / 24 / HOUR:4.1f}  ALERT  {event}"),
        clock=lambda: now[0],
    )
    signs.expect("backup", interval=24 * HOUR, grace=2 * HOUR)
    signs.expect("cleaner", interval=1 * HOUR, grace=0.5 * HOUR)
    print("the backup dies on day 3 and is repaired on day 6; the cleaner runs all the time")
    for hour in range(1, 8 * 24):
        now[0] = hour * HOUR
        signs.sign("cleaner")
        if hour % 24 == 0 and not 3 <= hour // 24 < 6:
            signs.sign("backup")
        signs.check()
    print(f"missing at the end: {signs.missing()}")
    print(f"a sign from day 1 that was stuck in a queue counts: {signs.sign('backup', 24 * HOUR)}")


if __name__ == "__main__":
    main()
