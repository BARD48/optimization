"""Six ways for a group of processes to end, judged by exit code and by counters."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.measurement.kill_evidence import KillEvidence, baseline
from velopt.measurement.kill_evidence.benchmark import FATES, judge


def _text(killed: bool | None) -> str:
    return "unknown" if killed is None else "yes" if killed else "no"


def main() -> None:
    print("killed for lack of memory? (made-up groups)")
    print(f"  {'what happened':<36}{'truth':<7}{'exit code':<11}{'counters':<10}reason")
    with tempfile.TemporaryDirectory() as folder:
        for fate in FATES:
            verdict = judge(Path(folder), fate)
            print(
                f"  {fate.name:<36}{_text(fate.truth):<7}"
                f"{_text(baseline.killed_for_memory(fate.exit_code)):<11}"
                f"{_text(verdict.killed):<10}{verdict.reason}"
            )
    now = KillEvidence().verdict()
    print(f"this process's own group: {_text(now.killed)} ({now.reason})")


if __name__ == "__main__":
    main()
