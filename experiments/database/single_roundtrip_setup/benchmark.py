"""New connections with seven settings each, as a pool opens them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

SECURITY = {"default_transaction_read_only": "on", "app.tenant": "7"}
SETTINGS = {
    "statement_timeout": "30s",
    "lock_timeout": "2s",
    "idle_in_transaction_session_timeout": "60s",
    "work_mem": "16MB",
    "timezone": "UTC",
}


@dataclass(frozen=True)
class Outcome:
    settings: list[list[str]]
    statements: int


class State:
    def __init__(self, connections: int) -> None:
        self.connections = connections
        self.schema = scratch()
        self.db = self.schema.__enter__()

    def close(self) -> None:
        self.schema.__exit__(None, None, None)


def _variant(together: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        import psycopg

        from experiments.database.single_roundtrip_setup import baseline, optimized

        class Counting(psycopg.Connection[Any]):
            statements = 0

            def execute(self, *args: Any, **options: Any) -> Any:
                self.statements += 1
                return super().execute(*args, **options)

        setup = optimized.setup_session if together else baseline.setup_session
        found, statements = [], 0
        for _ in range(state.connections):
            with Counting.connect(state.db.dsn, autocommit=True) as connection:
                setup(connection, SECURITY, SETTINGS)
                statements += connection.statements
                rows = connection.execute(
                    "SELECT current_setting(name) FROM unnest(%s::text[]) name",
                    ([*SECURITY, *SETTINGS],),
                )
                found.append([value for (value,) in rows])
        return Outcome(found, statements)

    return run


SUITE = Suite(
    technique="database.single_roundtrip_setup",
    variants=(
        Variant("one by one", _variant(False), State, State.close, unavailable),
        Variant("together", _variant(True), State, State.close, unavailable),
    ),
    datasets={"small": lambda: 2, "medium": lambda: 6, "large": lambda: 15},
    equivalent=lambda a, b: a.settings == b.settings,
    observe=lambda outcome: {"setup_statements": outcome.statements},
    notes="opening the connections is part of the time, as it is in a pool",
)
