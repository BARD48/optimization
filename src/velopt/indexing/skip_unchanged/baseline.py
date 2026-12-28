"""The usual way: empty the output and process every input again."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from velopt.indexing.skip_unchanged.optimized import RunReport


def run_all(
    inputs: Mapping[str, bytes],
    process: Callable[[str, bytes], object],
    clear: Callable[[], object],
) -> RunReport:
    """Process everything. Always right, and always the full price."""
    clear()
    report = RunReport(added=list(inputs), full=True)
    for key, content in inputs.items():
        try:
            process(key, content)
        except Exception as error:
            report.failed[key] = error
    return report
