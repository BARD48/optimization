"""Change a pipeline of four steps and see which of them run again."""

from __future__ import annotations

from velopt.caching.changed_step_replay import Step, StepRunner


def main() -> None:
    def pipeline(rounding: int) -> list[Step]:
        return [
            Step("numbers", lambda text: [float(part) for part in text.split()], ("text",)),
            Step("total", sum, ("numbers",)),
            Step(
                "rounded",
                lambda total: round(total, rounding),
                ("total",),
                version=f"round to {rounding}",
            ),
            Step("line", "{}: {}".format, ("title", "rounded")),
        ]

    runner = StepRunner()

    def show(change: str, rounding: int, **inputs: str) -> None:
        outputs, executed = runner.run(pipeline(rounding), inputs)
        print(f"{change:<24}{outputs['line']:<14}ran: {', '.join(executed) or 'nothing'}")

    show("first run", 1, text="1.25 2.5", title="sum")
    show("no change", 1, text="1.25 2.5", title="sum")
    show("another title", 1, text="1.25 2.5", title="total")
    show("another rounding", 2, text="1.25 2.5", title="total")
    show("other text, same total", 2, text="2.5 1.25", title="total")


if __name__ == "__main__":
    main()
