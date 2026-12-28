"""Set up new sessions both ways and compare the times with that of the connection itself."""

from __future__ import annotations

import time
from statistics import median

from velopt.database._postgres import scratch, unavailable

SECURITY = {"default_transaction_read_only": "on", "app.tenant": "7"}
SETTINGS = {
    "statement_timeout": "30s",
    "lock_timeout": "2s",
    "idle_in_transaction_session_timeout": "60s",
    "work_mem": "16MB",
    "timezone": "UTC",
}


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return

    from experiments.database.single_roundtrip_setup import baseline, optimized

    times: dict[str, list[float]] = {"connect": [], "one by one": [], "together": []}
    with scratch() as db:
        for _ in range(5):
            for name, module in (("one by one", baseline), ("together", optimized)):
                started = time.perf_counter()
                with db.connect() as connection:
                    connected = time.perf_counter()
                    module.setup_session(connection, SECURITY, SETTINGS)
                    times[name].append(time.perf_counter() - connected)
                    times["connect"].append(connected - started)
                    row = connection.execute("SHOW statement_timeout").fetchone()
                assert row == ("30s",)
    for name, seconds in times.items():
        print(f"{name:10} {median(seconds) * 1000:6.1f} ms for each connection")


if __name__ == "__main__":
    main()
