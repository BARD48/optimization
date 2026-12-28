"""Finds out at start what every request would otherwise find out later.

Each thing the program cannot work without gets a named check. All of them run, so one start shows
all problems. If a required one failed, the program ends with a status that its supervisor notices.
An optional one that failed is reported as degraded, and the program can ask for that later.
"""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TextIO


class CheckFailed(Exception):
    """Raise this in a check to explain the problem. Its text is printed, so write it for that."""


@dataclass(frozen=True, slots=True)
class Check:
    """``run`` returns when all is well. Raising, or returning ``False``, is a failure."""

    name: str
    run: Callable[[], object]
    required: bool = True
    timeout: float = 10.0
    hint: str = ""  #: what to do about it; printed with the failure

    def __post_init__(self) -> None:
        if not self.name or self.timeout <= 0:
            raise ValueError("a check needs a name and a timeout above 0")


@dataclass(frozen=True, slots=True)
class Finding:
    name: str
    required: bool
    seconds: float
    problem: str = ""  #: empty when the check passed
    hint: str = ""


@dataclass(frozen=True, slots=True)
class StartupReport:
    """One finding for each check, in the order in which they were given."""

    findings: tuple[Finding, ...]

    @property
    def problems(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.problem and f.required)

    @property
    def degraded(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.problem and not f.required)

    @property
    def ready(self) -> bool:
        return not self.problems

    def __str__(self) -> str:
        lines = []
        for finding in self.findings:
            state = "ok" if not finding.problem else "FAILED" if finding.required else "degraded"
            lines.append(f"[{state:^8}] {finding.name}")
            if finding.problem:
                lines[-1] += f": {finding.problem}"
                if finding.hint:
                    lines.append(f"{'':11}{finding.hint}")
        return "\n".join(lines)


def check_startup(checks: Iterable[Check], *, secrets: Sequence[str] = ()) -> StartupReport:
    """Run the checks one after the other, in the given order, each within its time limit.

    A failure never keeps the next check from running. The report shows the text of
    :class:`CheckFailed` only; of any other exception it shows just the type, because messages of
    drivers like to quote connection strings. Every value in ``secrets`` is masked wherever it
    would appear in the report.

    A check that is over its limit counts as failed. Its thread cannot be stopped; it is a daemon,
    so it does not keep the process from ending.
    """
    checks = list(checks)
    names = [check.name for check in checks]
    if len(set(names)) != len(names):
        raise ValueError("every check needs a name of its own")
    hidden = sorted({secret for secret in secrets if secret}, key=len, reverse=True)

    def clean(text: str) -> str:
        for secret in hidden:
            text = text.replace(secret, "***")
        return text

    findings = []
    for check in checks:
        began = time.monotonic()
        problem = _problem(check)
        findings.append(
            Finding(
                clean(check.name),
                check.required,
                time.monotonic() - began,
                clean(problem),
                clean(check.hint),
            )
        )
    return StartupReport(tuple(findings))


def exit_unless_ready(
    checks: Iterable[Check],
    *,
    secrets: Sequence[str] = (),
    status: int = 1,
    output: TextIO | None = None,
) -> StartupReport:
    """Print the report if anything is wrong, and end the process if a required check failed.

    Raises ``SystemExit(status)``. Otherwise returns the report, whose ``degraded`` part says what
    to do without.
    """
    if not status:
        raise ValueError("status 0 would tell the supervisor that all is well")
    report = check_startup(checks, secrets=secrets)
    if report.problems or report.degraded:
        print(report, file=output or sys.stderr, flush=True)
    if not report.ready:
        raise SystemExit(status)
    return report


def _problem(check: Check) -> str:
    """What went wrong, or an empty text."""
    outcome = [f"no answer within {check.timeout:g} s"]

    def run() -> None:
        try:
            result = check.run()
        except CheckFailed as error:
            outcome[0] = str(error) or "failed"
        except BaseException as error:  # also SystemExit: in a thread it would end nothing
            outcome[0] = f"raised {type(error).__name__}"
        else:
            outcome[0] = "returned False" if result is False else ""

    thread = threading.Thread(target=run, name=f"startup check {check.name}", daemon=True)
    thread.start()
    thread.join(check.timeout)
    return outcome[0]
