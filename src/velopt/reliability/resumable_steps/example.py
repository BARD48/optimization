"""Interrupt a job in its third step and run it again."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from velopt.reliability.resumable_steps import StepLog


def main() -> None:
    power = {"on": False}

    def download(state: Any) -> Any:
        print("  download")
        return {"file": state, "bytes": 1200}

    def convert(state: Any) -> Any:
        print("  convert")
        return {**state, "pages": 3}

    def publish(state: Any) -> Any:
        print("  publish")
        if not power["on"]:
            raise SystemError("power cut")
        return f"{state['file']}: {state['pages']} pages"

    steps = [("download", download), ("convert", convert), ("publish", publish)]
    with tempfile.TemporaryDirectory() as folder:
        for attempt in ("first", "second", "third"):
            print(f"{attempt} run")
            with StepLog(Path(folder) / "steps.db") as log:  # opened anew, as after a restart
                try:
                    print(f"  result: {log.run('report-7', steps, 'report.pdf')}")
                except SystemError as error:
                    print(f"  {error}; done so far: {log.done('report-7')}")
            power["on"] = True


if __name__ == "__main__":
    main()
