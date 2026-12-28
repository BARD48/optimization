"""The beginning of a manual, or the places about the filter."""

from __future__ import annotations

from velopt.serialization.focused_excerpt import baseline, excerpt

MANUAL = (
    "Thank you for choosing this pump. Read these pages before the first use and keep them. "
    "Place the pump on level ground. Connect the hose and switch it on. The pump stops by itself "
    "when the tank is full. Clean the filter once a month: open the lid, take the filter out and "
    "rinse it with cold water. Never run the pump dry. Store it in a room that is free from "
    "frost. A new filter costs twelve euros and is sold by your dealer. We wish you a good day."
)


def main() -> None:
    question = "How often do I clean the FILTER, and what does a new one cost?"
    wanted = ["filter", "clean", "cost"]
    print(f"{len(MANUAL)} characters; {question}")
    print(f"beginning: {baseline.head(MANUAL, wanted, 150).text}")
    found = excerpt(MANUAL, wanted, 150, windows=2)
    print(f"focused:   {found.text}")
    print(f"{len(found.text)} characters from {found.spans}")


if __name__ == "__main__":
    main()
