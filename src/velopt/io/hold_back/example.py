"""Pass a text on while it arrives, without letting a secret through."""

from __future__ import annotations

from velopt.io.hold_back import ForbiddenText, HoldBack


def main() -> None:
    secret = "tr0ub4dor"
    chunks = ["The meeting is at noon, ", "the room is open. ", "The password is tr0", "ub4dor."]
    print(f"any chunk by itself holds the secret: {any(secret in chunk for chunk in chunks)}")
    check = HoldBack.for_terms([secret])
    try:
        for chunk in chunks:
            print(f"in {chunk!r:28} out {check.feed(chunk)!r}  (held: {check.held})")
        print(f"rest {check.finish()!r}")
    except ForbiddenText as error:
        print(f"stopped at character {error.position}; still clean before it: {error.clean!r}")


if __name__ == "__main__":
    main()
