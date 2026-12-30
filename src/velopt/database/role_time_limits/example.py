"""The same slow statement, sent by the web role and by the role for maintenance."""

from __future__ import annotations

import time

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    import psycopg

    from velopt.database.role_time_limits import baseline, limit_role, verify_time_limit

    with scratch() as db:
        web, maintenance = f"{db.name}_web", f"{db.name}_maintenance"
        for role, seconds in ((web, 0.1), (maintenance, 3600)):
            db.admin.execute(f"CREATE ROLE {role} LOGIN PASSWORD 'only-for-this-example'")
            limit_role(db.admin, role, seconds)
        try:
            for role in (web, maintenance):
                conninfo = psycopg.conninfo.make_conninfo(
                    db.dsn, user=role, password="only-for-this-example", options=""
                )
                with baseline.open_session(conninfo) as connection:
                    limit = verify_time_limit(connection, at_most=3600)
                    print(f"{role.rpartition('_')[2]}: a statement may take {limit:g} s")
                    start = time.perf_counter()
                    try:
                        connection.execute("SELECT pg_sleep(0.3)")
                        print("  finished", end="")
                    except psycopg.errors.QueryCanceled as error:
                        print(f"  {error}", end="")
                    print(f" after {time.perf_counter() - start:.2f} s")
                    answer = connection.execute("SELECT 'the connection still works'").fetchone()
                    print(f"  {answer[0] if answer else ''}")
        finally:
            for role in (web, maintenance):
                db.admin.execute(f"DROP ROLE {role}")


if __name__ == "__main__":
    main()
