"""Six tables with long texts, exported by one connection and by four."""

from __future__ import annotations

import threading
import zlib
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

SHARES = (0.3, 0.25, 0.2, 0.1, 0.1, 0.05)
READERS = 4


class Checksum:
    """A sink that keeps no data, only a checksum of it."""

    def __init__(self) -> None:
        self.value = 0

    def __enter__(self) -> Checksum:
        return self

    def __exit__(self, *error: object) -> None:
        self.value ^= 0xFFFFFFFF

    def write(self, data: bytes) -> None:
        self.value = zlib.crc32(data, self.value)


class State:
    def __init__(self, rows: int) -> None:
        self.schema = scratch()
        self.db = self.schema.__enter__()
        self.tables = [f"part_{number}" for number in range(len(SHARES))]
        with self.db.connect() as connection:
            for table, share in zip(self.tables, SHARES, strict=True):
                connection.execute(
                    f"CREATE TABLE {table} AS SELECT n AS id, n * 1.0137 AS price,"
                    " timestamptz '2020-01-01 12:00Z' + n * interval '1 minute' AS at,"
                    " repeat(md5(n::text) || E' a line of text\\n', 400) AS body"
                    " FROM generate_series(1, %s::int) n",
                    (max(1, int(rows * share)),),
                )

    def close(self) -> None:
        self.schema.__exit__(None, None, None)


def _variant(parallel: bool) -> Callable[[State], Any]:
    def run(state: State) -> tuple[dict[str, int], dict[str, int]]:
        from velopt.database.parallel_snapshot import baseline, optimized

        sums: dict[str, Checksum] = {}
        guard = threading.Lock()

        def open_sink(table: str) -> Any:
            with guard:
                sums[table] = Checksum()
            return sums[table]

        if parallel:
            rows = optimized.export_tables(
                state.db.connect, state.tables, open_sink, readers=READERS
            )
        else:
            rows = baseline.export_tables(state.db.connect, state.tables, open_sink)
        return rows, {table: sums[table].value for table in state.tables}

    return run


SUITE = Suite(
    technique="database.parallel_snapshot",
    variants=(
        Variant("one reader", _variant(False), State, State.close, unavailable),
        Variant(f"{READERS} readers", _variant(True), State, State.close, unavailable),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 1_500, "large": lambda: 5_000},
    notes="the connections are part of the time; reader and server share this machine",
)
