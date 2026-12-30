"""A program gets a new option, then a new default: which stored results stay valid?"""

from __future__ import annotations

from velopt.caching.stable_fingerprint import Fingerprint, baseline


def main() -> None:
    old = {"width": 800, "language": "en"}
    before = Fingerprint(original=old)
    # "sharpen" is new. Its reference, False, is what the program did before.
    after = Fingerprint(original=old, later={"sharpen": False}, irrelevant=["workers"])
    cases = {
        "new option at its reference": {**old, "sharpen": False, "workers": 4},
        "the default became True": {**old, "sharpen": True, "workers": 4},
    }
    for label, now in cases.items():
        kept = after.of(now) == before.of(old)
        usual = baseline.fingerprint(now) == baseline.fingerprint(old)
        print(f"{label:30} stored result valid: {kept}   digest of everything: {usual}")


if __name__ == "__main__":
    main()
