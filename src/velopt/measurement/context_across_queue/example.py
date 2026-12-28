"""A request queues a job; the first attempt fails; the trace still shows the whole story."""

from __future__ import annotations

import itertools
from collections.abc import Mapping

from velopt.measurement.context_across_queue import QueueSpan, QueueTrace


def main() -> None:
    spans: list[QueueSpan] = []
    now = [100.0]
    counter = itertools.count(1)
    trace = QueueTrace(
        spans.append,
        clock=lambda: now[0],
        timer=lambda: now[0],
        new_id=lambda size: f"{next(counter):0{2 * size}x}",
    )
    with trace.span("upload request"):
        job: Mapping[str, object] = trace.carrier()
        now[0] += 0.02
    for attempt in (1, 2):
        now[0] += 3.0
        try:
            with trace.carry_trace(job, "convert", attempt=attempt):
                now[0] += 1.0
                if attempt == 1:
                    raise OSError("disk full")
        except OSError:
            job = trace.requeued(job)
    root = next(span for span in spans if span.parent_id is None)
    for span in sorted(spans, key=lambda s: s.start):
        child = "  " if span.parent_id == root.context.span_id else ""
        note = f" attempt {span.attempt}" if span.attempt else ""
        note += f" failed: {span.error}" if span.error else ""
        print(f"{child}{span.name}: {span.duration:.2f} s{note}")
    print("one trace:", len({span.context.trace_id for span in spans}) == 1)


if __name__ == "__main__":
    main()
