"""A text column with numbers, one in ten of which is none."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable


class State:
    def __init__(self, rows: int) -> None:
        self.schema = scratch()
        self.db = self.schema.__enter__()
        self.connection = self.db.connect()
        self.connection.execute(
            "CREATE TABLE import AS SELECT CASE WHEN n %% 10 = 0 THEN 'n/a ' || n"
            " ELSE (n * 1.37)::text END AS value FROM generate_series(1, %s::int) n",
            (rows,),
        )
        self.connection.execute("VACUUM ANALYZE import")

    def close(self) -> None:
        self.connection.close()
        self.schema.__exit__(None, None, None)


def _variant(ask_first: bool) -> tuple[Callable[[State], Any], Callable[[int], State]]:
    def setup(rows: int) -> State:
        from experiments.database.convert_without_exceptions import baseline, optimized

        state = State(rows)
        module = optimized if ask_first else baseline
        module.create_converter(state.connection, "to_number_or_null", "numeric")
        return state

    def run(state: State) -> Any:
        return state.connection.execute(
            "SELECT count(*), count(number), sum(number)"
            " FROM (SELECT to_number_or_null(value) AS number FROM import OFFSET 0) converted"
        ).fetchone()

    return run, setup


_CATCH, _CATCH_SETUP = _variant(ask_first=False)
_ASK, _ASK_SETUP = _variant(ask_first=True)

SUITE = Suite(
    technique="database.convert_without_exceptions",
    variants=(
        Variant("catch the error", _CATCH, _CATCH_SETUP, State.close, unavailable),
        Variant("ask first", _ASK, _ASK_SETUP, State.close, unavailable),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 20_000, "large": lambda: 100_000},
)
