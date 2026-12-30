"""A dependency dies and recovers; the clock is moved by hand."""

from __future__ import annotations

from velopt.reliability.cooldown import Breaker, CoolingDown


def main() -> None:
    now = [0.0]
    down = [True]
    breaker = Breaker(failures=3, rest=30, clock=lambda: now[0])

    def call() -> str:
        try:
            with breaker.guard("search"):
                now[0] += 5 if down[0] else 0.1
                if down[0]:
                    raise TimeoutError
                return "answered"
        except TimeoutError:
            return "waited five seconds for nothing"
        except CoolingDown as refusal:
            return f"refused at once ({refusal})"

    def show() -> None:
        moment = now[0]
        print(f"{moment:5.1f} s  {call():<62} {breaker.state('search')}")

    for _ in range(5):
        show()
        now[0] += 1
    now[0] = 50
    show()  # one call looks, and the dependency is still down
    down[0] = False
    show()
    now[0] = 90
    show()
    show()


if __name__ == "__main__":
    main()
