"""Watch the estimate find a quota of 45 calls a minute, and what the refusals cost."""

from __future__ import annotations

from velopt.concurrency.learned_quota import LearnedQuota


def main() -> None:
    now, quota = 0.0, 45
    learned = LearnedQuota(start=10, clock=lambda: now)
    for minute in range(12):
        if minute == 7:
            quota = 20
            print("the service becomes stricter")
        now = minute * 60 + 10.0
        believed = learned.estimate("service")
        accepted = refused = 0
        while learned.ask("service") == 0:
            if accepted < quota:
                accepted += 1
            else:
                refused += 1
                learned.refused("service")
        print(f"minute {minute:2}: estimate {believed:3}, accepted {accepted:3}, refused {refused}")


if __name__ == "__main__":
    main()
