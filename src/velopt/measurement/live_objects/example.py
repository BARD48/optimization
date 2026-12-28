"""Sessions that are closed, dropped after an error, or forgotten in a list."""

from __future__ import annotations

from velopt.measurement.live_objects import LiveGauge
from velopt.measurement.live_objects.baseline import HandGauge

by_hand, live = HandGauge(), LiveGauge["Session"]()


class Session:
    def __init__(self, user: str) -> None:
        self.user = user
        by_hand.opened()
        live.track(self)

    def answer(self, question: str) -> str:
        if not question:
            raise ValueError("an empty question")
        return question.upper()

    def close(self) -> None:
        by_hand.closed()


def main() -> None:
    history = []
    for number, question in enumerate(["hello", "", "how are you", "", "bye"]):
        session = Session(f"user {number}")
        try:
            session.answer(question)
            session.close()
        except ValueError:
            continue  # Nobody closes this one.
        finally:
            if number == 4:
                history.append(session)  # Closed, but still held.
            del session
    print("open, counted by hand:", by_hand.count)
    print("alive, by the gauge:  ", live.count)
    print("still held:", [session.user for session in live.alive()])


if __name__ == "__main__":
    main()
