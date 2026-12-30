"""Three runs over a few notes: the first, one with a change and a failure, and the repair."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.indexing.skip_unchanged import Manifest, RunReport


def main() -> None:
    output: dict[str, str] = {}

    def process(key: str, content: bytes) -> None:
        output[key] = content.decode().upper()

    def show(title: str, report: RunReport) -> None:
        print(
            f"{title:<18} added={report.added} changed={report.changed} removed={report.removed} "
            f"unchanged={report.unchanged} failed={list(report.failed)}"
        )

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "manifest"
        notes = {"a": b"first", "b": b"second", "c": b"third"}

        def run(title: str) -> None:
            show(
                title,
                Manifest(path, "upper-1").run(
                    notes, process, lambda key: output.pop(key, None), output.clear
                ),
            )

        run("first run")
        notes = {"a": b"first", "b": b"\xff broken", "d": b"fourth"}
        run("one is broken")
        notes["b"] = b"mended"
        run("only b is left")
    print(f"output: {output}")


if __name__ == "__main__":
    main()
