"""A nightly sync: an ordinary night, an unreachable source, and a real clean-up."""

from __future__ import annotations

from velopt.reliability.mass_change_guard import DeletionPolicy, guard_deletions


def main() -> None:
    held = {f"doc-{number}" for number in range(500)}
    policy = DeletionPolicy(max_share=0.1, minimum=5)

    decision = guard_deletions(held, held - {"doc-1", "doc-2"}, policy)
    print("ordinary night:   ", decision)
    held -= decision.delete

    decision = guard_deletions(held, [], policy)
    print("source looks empty:", decision)

    kept = {name for name in held if name.endswith(("0", "5"))}
    decision = guard_deletions(held, kept, policy)
    print("real clean-up:     ", decision)
    again = guard_deletions(held, kept, policy, confirmation=decision.digest)
    print("after confirming:  ", again)
    other = guard_deletions(held, sorted(kept)[1:], policy, confirmation=decision.digest)
    print("one more is gone:  ", other)


if __name__ == "__main__":
    main()
