"""A service with a missing table, a hanging mail server and a driver that quotes a password."""

from __future__ import annotations

import sys
import threading

from velopt.reliability.fail_first_guard import Check, CheckFailed, exit_unless_ready


def main() -> None:
    password = "correct-horse"

    def database() -> None:
        raise ConnectionError(f"cannot connect with password={password}")

    def schema() -> None:
        raise CheckFailed(f"table 'orders' is missing (asked with {password})")

    release = threading.Event()
    checks = [
        Check("disk", lambda: True),
        Check("database", database, hint="Is DATABASE_URL right?"),
        Check("schema", schema, hint="Run the migrations first."),
        Check("mail", lambda: release.wait(5), required=False, timeout=0.05),
    ]
    try:
        exit_unless_ready(checks, secrets=[password], output=sys.stdout)
    except SystemExit as end:
        print(f"the process would end with status {end.code}")
    report = exit_unless_ready([checks[0], checks[3]], output=sys.stdout)
    print(f"started, without: {', '.join(finding.name for finding in report.degraded)}")
    release.set()


if __name__ == "__main__":
    main()
