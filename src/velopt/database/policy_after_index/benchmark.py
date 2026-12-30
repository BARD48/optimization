"""Text searches by one tenant in a table that belongs to many."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import Scratch, scratch, unavailable

#: Rows of all tenants; {role} may read its tenant's rows and those that are shared.
TABLE = """
CREATE TABLE doc (
    id bigint PRIMARY KEY, tenant text, shared boolean NOT NULL, body text NOT NULL,
    words tsvector GENERATED ALWAYS AS (to_tsvector('simple', body)) STORED
);
CREATE INDEX doc_words ON doc USING gin (words);
ALTER TABLE doc ENABLE ROW LEVEL SECURITY;
CREATE POLICY doc_read ON doc FOR SELECT USING (
    current_setting('app.tenant', true) <> ''
    AND (tenant = current_setting('app.tenant', true) OR shared)
);
CREATE ROLE {role};
GRANT USAGE ON SCHEMA {schema} TO {role};
GRANT SELECT ON doc TO {role};
"""


@dataclass
class State:
    schema: Any
    db: Scratch
    connection: Any


def create(db: Scratch, connection: Any, rows: int) -> str:
    """The table, its policy, a role to search with and the function. Returns the role's name."""
    from velopt.database.policy_after_index import optimized

    role = f"{db.name}_app"
    connection.execute(TABLE.format(role=role, schema=db.name))
    connection.execute(
        "INSERT INTO doc SELECT n, 'tenant-' || n %% 7, n %% 50 = 0,"
        " 'word' || n %% 997 || ' common part' || n %% 13 FROM generate_series(1, %s) n",
        (rows,),
    )
    connection.execute("VACUUM ANALYZE doc")  # also brings the index in order after the load
    optimized.create_policy_search(
        connection,
        "doc_search",
        "doc",
        columns=("id", "tenant", "body"),
        match_column="words",
        identity="app.tenant",
        role=role,
    )
    return role


def drop_role(connection: Any, role: str) -> None:
    connection.execute(f"RESET ROLE; DROP OWNED BY {role}; DROP ROLE {role}")


def _setup(rows: int) -> State:
    schema = scratch()
    db = schema.__enter__()
    connection = db.connect()
    role = create(db, connection, rows)
    connection.execute(f"SET ROLE {role}")
    connection.execute("SET app.tenant = 'tenant-3'")
    return State(schema, db, connection)


def _teardown(state: State) -> None:
    drop_role(state.connection, f"{state.db.name}_app")
    state.connection.close()
    state.schema.__exit__(None, None, None)


def _variant(function: bool) -> Callable[[State], list[list[tuple[Any, ...]]]]:
    def run(state: State) -> list[list[tuple[Any, ...]]]:
        from velopt.database.policy_after_index import baseline

        found = []
        for wanted in ("'word3'", "'word10' & 'part10'", "'nothing'"):  # two find something
            if function:
                rows = state.connection.execute(
                    "SELECT * FROM doc_search(%s::tsquery)", (wanted,)
                ).fetchall()
            else:
                rows = baseline.policy_search(
                    state.connection, "doc", ("id", "tenant", "body"), "words", wanted
                )
            found.append(sorted(rows))
        return found

    return run


SUITE = Suite(
    technique="database.policy_after_index",
    variants=(
        Variant("policy scan", _variant(False), _setup, _teardown, unavailable),
        Variant("index, then policy", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={
        "small": lambda: 3_000,
        "medium": lambda: 30_000,
        "large": lambda: 100_000,
    },
    observe=lambda outcome: {"rows": sum(map(len, outcome))},
    notes="three searches for rare words by one of seven tenants",
)
