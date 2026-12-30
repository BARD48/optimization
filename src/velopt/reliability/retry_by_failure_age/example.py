"""One call is cut off at once, another one waits for nothing."""

from __future__ import annotations

from velopt.reliability.retry_by_failure_age import retry_quick_failures


def try_once_broken(name: str, seconds: float) -> None:
    """The first attempt fails after ``seconds``; a second one would succeed."""
    now, attempts = 0.0, 0

    def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    def call(left: float) -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            sleep(seconds)
            raise ConnectionResetError("connection reset")
        sleep(0.2)
        return "an answer"

    try:
        result = retry_quick_failures(call, repeatable=True, clock=lambda: now, sleep=sleep)
    except ConnectionResetError as error:
        result = f"{error} ({error.__notes__[0]})"
    print(f"{name}: {attempts} attempts in {now:.2f} s: {result}")


def main() -> None:
    try_once_broken("cut off", 0.01)
    try_once_broken("no answer", 8.0)


if __name__ == "__main__":
    main()
