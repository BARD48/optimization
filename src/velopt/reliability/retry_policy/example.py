"""Watch a policy decide, on a clock that does not really wait."""

from __future__ import annotations

from velopt.reliability.retry_policy import Retry, Transient


def main() -> None:
    now = [0.0]

    def sleep(seconds: float) -> None:
        now[0] += seconds
        print(f"    waits {seconds:.2f} s")

    policy = Retry(attempts=4, clock=lambda: now[0], sleep=sleep, uniform=lambda: 0.5)
    script: list[Exception | str] = []

    def request() -> str:
        answer = script.pop(0)
        if isinstance(answer, Exception):
            print(f"  attempt: {type(answer).__name__} {answer}")
            raise answer
        print(f"  attempt: {answer}")
        return answer

    def show(title: str, answers: list[Exception | str], *, idempotent: bool = True) -> None:
        print(title)
        script[:] = answers
        try:
            policy.call(request, idempotent=idempotent)
        except Exception as error:
            notes = getattr(error, "__notes__", ["the error is permanent"])
            print(f"  given up: {notes[0]}")

    down = ConnectionError
    show("an outage that passes", [down("reset"), Transient("busy", retry_after=3), "fine"])
    show("a mistake in the request", [ValueError("no such field"), "never asked"])
    show("a server that does not answer", [TimeoutError(), TimeoutError(), "never asked"])
    show("an order that must not be sent twice", [down("reset"), "never asked"], idempotent=False)

    def layer() -> str:
        return policy.call(request, idempotent=True)

    print("two layers that both want to retry")
    script[:] = [down("reset"), down("reset"), "fine"]
    policy.call(layer, idempotent=True)


if __name__ == "__main__":
    main()
