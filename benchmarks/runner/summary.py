"""Turn a folder of benchmark files into ``SUMMARY.md``: ``python summary.py FOLDER``."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from velopt.bench.runner import _bytes, _seconds

HEADER = """# What was measured here

{environment}

Before anything was timed, the answer of every variant was compared with its reference's, by the
rule that its suite states. Times are medians of {rounds} mirrored rounds (A B B A) on synthetic
data. "Python peak" is what Python itself allocated during one separate run; "process peak" is what
a fresh process needed on top of the same process without the run. "vs ref" is wall time divided by
the reference's, so below 1 is faster. A dash means not measured, never zero. These are small,
isolated operations: they say nothing about how much faster a whole program becomes, and
percentages of different rows must not be added up. Where a row says "see facts", the point of the
technique is not its speed but the observed facts.

"""


def _environment(report: dict[str, Any]) -> str:
    env = report["environment"]
    return (
        f"{env['implementation']} {env['python']}, {env['system']} {env['release']}, "
        f"{env['machine']}, {env['logical_cpus']} logical processors, "
        f"{'with' if env.get('compiled_extension') else 'without'} the compiled extension."
    )


def _facts(observed: dict[str, float]) -> str:
    return ", ".join(f"{key} {value:g}" for key, value in observed.items()) or "-"


def _dash(text: str) -> str:
    return "-" if text == "n/a" else text


def render(folder: Path) -> str:
    reports = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(folder.glob("*.json"))
        if path.name != "not_measured.json"
    ]
    if not reports:
        raise SystemExit(f"no benchmark file in {folder.name}")
    machines = sorted({_environment(report) for report in reports})
    rounds = sorted({report["settings"]["rounds"] for report in reports})
    lines = [
        HEADER.format(environment=" ".join(machines), rounds="/".join(map(str, rounds))),
        "| Technique | Data | Variant | Wall | vs ref | CPU | Python peak | Process peak "
        "| Observed facts |",
        "|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for report in reports:
        base: dict[str, float] = {
            result["size"]: result["wall_median_s"]
            for result in report["results"]
            if result["variant"] == report["reference"]
        }
        for result in report["results"]:
            if result["skipped"]:
                cells = [f"not run: {result['skipped']}", "-", "-", "-", "-", "-"]
            else:
                ratio = result["wall_median_s"] / base[result["size"]]
                mark = f"{ratio:.2f}" + (" (see facts)" if report["time_is_secondary"] else "")
                if result["variant"] == report["reference"]:
                    mark = "reference"
                cells = [
                    _seconds(result["wall_median_s"]),
                    mark,
                    _dash(_seconds(result["cpu_s"])),
                    _dash(_bytes(result["python_peak_bytes"])),
                    _dash(_bytes(result.get("process_peak_bytes"))),
                    _facts(result["observed"]),
                ]
            name = f"`{report['technique']}`"
            lines.append(f"| {' | '.join([name, result['size'], result['variant'], *cells])} |")
    missing = folder / "not_measured.json"
    if missing.is_file():
        lines += ["", "## Not measured here", ""]
        for name, reason in json.loads(missing.read_text(encoding="utf-8")).items():
            lines.append(f"- `{name}`: {reason}")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    folder = Path(argv[0])
    (folder / "SUMMARY.md").write_text(render(folder), encoding="utf-8", newline="\n")
    print(folder.name + "/SUMMARY.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
