"""One job that works, waits long for something, hangs, and is started again."""

from __future__ import annotations

from velopt.reliability.progress_heartbeat import JobPulse, Pulse, PulseWatch


def main() -> None:
    now = 0.0
    table: dict[str, Pulse] = {}  # stands for a row in a database

    def start() -> JobPulse:
        return JobPulse(lambda pulse: table.update(job=pulse), every=5, clock=lambda: now)

    watch = PulseWatch(stalled_after=30, slow_after=120, clock=lambda: now)

    def look(title: str) -> None:
        print(f"{now:5.0f} s  {title:<42} {watch.see('job', table.get('job')).value}")

    look("queued, no pulse yet")
    worker = start()
    for _ in range(60):
        now += 10
        worker.advance()
        watch.see("job", table["job"])
    look("ten minutes of steady work")
    for _ in range(15):
        now += 10
        worker.alive()
        watch.see("job", table["job"])
    look("waits for a slow partner, asks regularly")
    now += 30
    look("hangs in a call that never returns")
    worker = start()
    worker.advance()
    look("started again")
    worker.drain()
    look("asked to stop, finishes what it has")
    now += 20
    worker.advance()
    worker.finish()
    look("finished")


if __name__ == "__main__":
    main()
