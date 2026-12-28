"""Change rules and see how many decisions are forgotten."""

from __future__ import annotations

from velopt.caching.selective_invalidation import Rule, RuleCache


def in_folder(condition: tuple[str, str], request: tuple[str, str]) -> bool:
    """A condition is a user (``*`` for all) and the beginning of a path."""
    return condition[0] in ("*", request[0]) and request[1].startswith(condition[1])


def main() -> None:
    rules = [Rule("team", "allow", ("*", "/public/")), Rule("ada", "allow", ("ada", "/"))]
    cache: RuleCache[tuple[str, str]] = RuleCache(rules, in_folder)
    requests = [
        (user, f"/{folder}/{number}")
        for user in ("ada", "bob")
        for folder in ("public", "private")
        for number in range(100)
    ]

    def allowed() -> int:
        return sum(cache.decide(request) for request in requests)

    print(f"{len(requests)} requests, {allowed()} allowed")
    steps = {
        "a deny that applies to nobody": Rule("d1", "deny", ("eve", "/")),
        "bob may not read /public/7": Rule("d2", "deny", ("bob", "/public/7")),
        "bob may read /private/1": Rule("a1", "allow", ("bob", "/private/1")),
    }
    for title, rule in steps.items():
        rules = [*rules, rule]
        forgotten = cache.replace(rules)
        print(f"{title}: {forgotten} decisions made again, {allowed()} allowed")


if __name__ == "__main__":
    main()
