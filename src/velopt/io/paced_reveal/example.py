"""Three bursts of text, shown in small steps."""

from __future__ import annotations

from velopt.io.paced_reveal import PacedReveal

PIECES = [
    (0.0, "Text often arrives "),
    (0.4, "in large pieces that are far apart, "),
    (1.0, "and jumps."),
]


def main() -> None:
    reveal = PacedReveal()
    pieces = list(PIECES)
    frame, now = 0.1, 0.0
    ended = False
    while not ended or reveal.pending:
        while pieces and pieces[0][0] <= now:
            reveal.push(pieces.pop(0)[1], now)
        if not pieces and not ended:
            reveal.end(now)
            ended = True
        if new := reveal.take(now):
            print(f"{now:4.1f} s  +{new!r}")
        now += frame
    print(reveal.shown)


if __name__ == "__main__":
    main()
