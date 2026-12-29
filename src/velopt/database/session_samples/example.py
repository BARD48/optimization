"""Half a second with a lock wait, a sleeping statement and an open transaction, sampled."""

from __future__ import annotations

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return

    from velopt.database.session_samples import SessionSampler, workload

    with scratch() as db, db.connect() as connection:
        workload.prepare(connection)
        sampler = SessionSampler(db.connect, interval=0.05)
        with sampler.running():
            workload.run(lambda name: db.connect(application_name=name), 0.5)
        report = sampler.report()
        for group in report.groups:
            if group.application in ("holder", "waiter", "sleeper"):
                wait = f"{group.wait_type}/{group.wait_event}" if group.wait_type else "-"
                print(
                    f"{group.application:8} {group.activity:20} {wait:22}"
                    f" about {group.seconds:.1f} s  {group.statement}"
                )
        print(f"{report.samples} samples, {report.sampling_seconds:.3f} s spent sampling")


if __name__ == "__main__":
    main()
