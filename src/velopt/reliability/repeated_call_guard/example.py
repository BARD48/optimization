"""A loop that is stuck on one search, and what the guard answers."""

from __future__ import annotations

from velopt.reliability.repeated_call_guard import RepeatGuard

CALLS = (
    ("search", {"text": "opening hours", "page": 1}),
    ("search", {"text": "opening hours", "page": 2}),  # another number is another call
    ("status", {"job": 7}),
    ("status", {"job": 7}),  # declared as changing: runs every time
    ("search", {"page": 1, "text": "opening hours"}),
    ("search", {"text": "Opening  hours", "page": 1}),
    ("search", {"text": "opening hours", "page": 1}),
    ("search", {"text": "opening hours", "page": 1}),
    ("search", {"text": "something new", "page": 1}),
)


def main() -> None:
    guard = RepeatGuard(changing=["status"])
    for name, arguments in CALLS:
        advice = guard.before(name, arguments)
        if advice.withdrawn:
            what, warning = "refused", advice.warning
        elif advice.run:
            what = "called"
            warning = guard.after(name, arguments, f"answer for page {arguments.get('page')}")
        else:
            what, warning = "from memory", advice.warning
        print(f"{name} {arguments}: {what}")
        if warning:
            print(f"    {warning}")
    print("still offered:", sorted({"search", "status"} - guard.withdrawn))


if __name__ == "__main__":
    main()
