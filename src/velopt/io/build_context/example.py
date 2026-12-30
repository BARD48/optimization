"""Look at what a build of a small project would send, before and after writing patterns."""

from __future__ import annotations

from velopt.io.build_context import context_report
from velopt.io.build_context.benchmark import IGNORE, Project


def main() -> None:
    project = Project(12)
    required = ["requirements.txt", "src/app/module_0.py"]
    for name, lines in (
        ("no patterns", ""),
        ("patterns", IGNORE),
        ("one pattern too many", IGNORE + "*.txt\n"),
    ):
        report = context_report(project.root, lines, required=required, max_bytes=100_000)
        print(f"{name}: {len(report.files)} files, {report.total_bytes:,} bytes")
        print("  largest:", ", ".join(f"{entry} {size:,}" for entry, size in report.by_entry()[:3]))
        for problem in report.problems or ["none"]:
            print(f"  problem: {problem}")
    project.remove()


if __name__ == "__main__":
    main()
