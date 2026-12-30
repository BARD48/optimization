"""Build a small package, change the times of its files as build tools do, and count compiling."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.reliability.precompiled_start import baseline, compile_tree, stale_bytecode
from velopt.reliability.precompiled_start.benchmark import ship, start, write_package


def main() -> None:
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root)
        write_package(folder, modules=12, functions=5)

        baseline.compile_tree(folder)
        ship(folder)
        print(f"compiled by time:  {start(folder).compiled} of 13 sources compiled at the start")

        report = compile_tree(folder)
        ship(folder)
        print(
            f"compiled by hash:  {start(folder).compiled} compiled; the build did {report.compiled}"
        )
        print(f"the build again:   {compile_tree(folder)}")

        (folder / "package" / "module_3.py").write_text("def value():\n    return 1000\n")
        changed = {path.name: reason for path, reason in stale_bytecode(folder).items()}
        print(f"one source changed: {changed}")
        print(f"the next start:    {start(folder).compiled} compiled, and the new version runs")


if __name__ == "__main__":
    main()
