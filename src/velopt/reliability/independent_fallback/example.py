"""An account runs out: its second model is skipped, the other account answers."""

from __future__ import annotations

from velopt.reliability.independent_fallback import Target, call_with_fallbacks


class Refused(ConnectionError):
    def __init__(self, resource: str) -> None:
        super().__init__(f"refused: {resource} is used up")
        self.resource = resource


def main() -> None:
    targets = [
        Target("large@first", frozenset({"account:first"})),
        Target("small@first", frozenset({"account:first"})),
        Target("small@second", frozenset({"account:second"})),
    ]

    def send(target: Target) -> str:
        print(f"  trying {target.name}")
        if "account:first" in target.uses:
            raise Refused("account:first")
        return f"answer from {target.name}"

    print(call_with_fallbacks(targets, send, used_up=lambda e: getattr(e, "resource", None)))


if __name__ == "__main__":
    main()
