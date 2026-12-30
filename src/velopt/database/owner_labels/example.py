"""Three programs share a server. One of them forgets its transactions."""

from __future__ import annotations

from contextlib import ExitStack

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from velopt.database.owner_labels import (
        baseline,
        connections_by_owner,
        labelled_connect,
        relabel,
    )

    owners = [("shop", "checkout")] * 2 + [("shop", "search")] + [("report", "nightly run")] * 3
    with scratch() as db, db.connect() as admin, ExitStack() as opened:
        for service, purpose in owners:
            connection = opened.enter_context(labelled_connect(db.dsn, service, purpose))
            connection.execute("SELECT 1")
            if service == "shop":
                connection.commit()
        opened.enter_context(baseline.connect(db.dsn, autocommit=True))
        pooled = opened.enter_context(labelled_connect(db.dsn, "shop", "checkout", autocommit=True))
        relabel(pooled, "shop", "search")

        print("without labels:", baseline.connections_by_state(admin))
        report = connections_by_owner(admin)
        print(f"{report.used} of {report.limit} places are taken")
        for group in report.groups:
            if group.service in ("shop", "report", None):
                owner = f"{group.service}/{group.purpose}" if group.service else "(no label)"
                print(f"{group.count:4} {owner:20} {group.user:10} {group.state}")


if __name__ == "__main__":
    main()
