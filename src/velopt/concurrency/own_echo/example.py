"""First only the echo comes back, then somebody speaks over it."""

from __future__ import annotations

from velopt.concurrency.own_echo import EchoCheck


def main() -> None:
    sent = [(n * 7 % 11) / 11 for n in range(100)]
    check = EchoCheck(floor=0.02)
    for frame in range(100):
        echo = 0.4 * sent[frame - 6] if frame >= 6 else 0.0
        voice = 0.5 if frame >= 80 else 0.0
        check.sent(frame, sent[frame])
        check.received(frame, echo + voice + 0.01)
        if frame in (79, 99):
            evidence = check.judge()
            print(frame, evidence.verdict.value, "delay", evidence.delay)


if __name__ == "__main__":
    main()
