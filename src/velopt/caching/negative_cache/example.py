"""Ask for something that does not exist, create it, and let the source fail once."""

from __future__ import annotations

from velopt.caching.negative_cache import Absent, NegativeCache


def main() -> None:
    table = {"ada": 1}
    queries: list[str] = []
    down = [False]

    def load(name: str) -> int:
        queries.append(name)
        if down[0]:
            raise TimeoutError("no answer")
        if name not in table:
            raise Absent(name)
        return table[name]

    cache: NegativeCache[str, int] = NegativeCache(ttl=600, absent_ttl=30)

    def ask(name: str) -> str:
        try:
            return f"found {cache.get(name, lambda: load(name))}"
        except Absent:
            return "does not exist"
        except TimeoutError as error:
            return f"error: {error}"

    answers = {ask("bob") for _ in range(100)}
    print(f"100 requests for a missing name: {answers}, {len(queries)} query")
    table["bob"] = 2
    cache.set("bob", 2)
    print(f"right after it was created: {ask('bob')}")
    down[0] = True
    print(f"while the source is down: {ask('eve')}")
    down[0] = False
    table["eve"] = 3
    print(f"a failure is not absence, so the next request asks again: {ask('eve')}")


if __name__ == "__main__":
    main()
