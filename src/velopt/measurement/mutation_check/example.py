"""Two checks that both pass. One of them would also pass if the code were wrong."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.measurement.mutation_check import survivors
from velopt.measurement.mutation_check.benchmark import CHECKS, SUBJECT, write_modules


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        write_modules(Path(folder), functions=1)
        print((Path(folder) / f"{SUBJECT}.py").read_text().strip())
        for check in ("weak", "thorough"):
            report = survivors(SUBJECT, f"{CHECKS}:{check}", path=[folder], workers=4)
            planted = len(report.survived) + len(report.caught) + len(report.timed_out)
            print(f"\nthe {check} check catches {len(report.caught)} of {planted} planted faults")
            for mutant in report.survived:
                print(f"  not noticed: {mutant}")


if __name__ == "__main__":
    main()
