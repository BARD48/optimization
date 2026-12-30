"""The same search as a tenant, with the policy alone and through the function."""

from __future__ import annotations

from velopt.database._postgres import Scratch, scratch, unavailable


def show(db: Scratch) -> None:
    from velopt.database.policy_after_index import baseline
    from velopt.database.policy_after_index.benchmark import create, drop_role

    with db.connect() as connection:
        role = create(db, connection, 10_000)
        try:
            connection.execute(f"SET ROLE {role}")
            for tenant in ("tenant-3", "tenant-4", ""):
                connection.execute("SELECT set_config('app.tenant', %s, false)", (tenant,))
                usual = baseline.policy_search(connection, "doc", ("id",), "words", "'word5'")
                found = connection.execute("SELECT id FROM doc_search('word5')").fetchall()
                print(
                    f"tenant {tenant or '(none)':<9} policy: {len(usual)} rows,"
                    f" function: {len(found)} rows, the same: {sorted(usual) == sorted(found)}"
                )
            with connection.transaction():
                connection.execute("SET LOCAL app.tenant = 'tenant-3'")

                def scans() -> tuple[int, int]:
                    row = connection.execute(
                        "SELECT seq_scan, idx_scan FROM pg_stat_xact_user_tables"
                        " WHERE relid = 'doc'::regclass"
                    ).fetchone()
                    return (row[0], row[1]) if row else (0, 0)

                start = scans()
                baseline.policy_search(connection, "doc", ("id",), "words", "'word5'")
                middle = scans()
                connection.execute("SELECT id FROM doc_search('word5')")
                end = scans()
            for title, a, b in (("policy", start, middle), ("function", middle, end)):
                print(f"{title:<9} full scans: {b[0] - a[0]}, index scans: {b[1] - a[1]}")
        finally:
            drop_role(connection, role)


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
