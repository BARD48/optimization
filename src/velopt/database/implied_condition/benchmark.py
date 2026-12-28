"""Places within ten kilometres, with a distance function written in Python."""

from __future__ import annotations

import math
import random
import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.implied_condition import baseline, optimized

EXACT = "distance(lat, lon, :lat, :lon) <= :km"
#: One degree of latitude is a little more than 111.1 km, so this band is a little too wide.
IMPLIED = "lat BETWEEN :lat - :km / 111.1 AND :lat + :km / 111.1"
HERE = {"lat": 39.92, "lon": 32.85, "km": 10.0}


class Map(NamedTuple):
    connection: sqlite3.Connection
    calls: list[None]


class Near(NamedTuple):
    rows: list[Any]
    calls: int


def distance(lat: float | None, lon: float | None, lat2: float, lon2: float) -> float | None:
    """Kilometres along the surface of a sphere the size of the earth."""
    if lat is None or lon is None:
        return None
    a, b, c, d = map(math.radians, (lat, lon, lat2, lon2))
    half = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(min(1.0, half)))


def open_map(count: int) -> Map:
    pick = random.Random(count)
    connection = sqlite3.connect(":memory:")
    calls: list[None] = []

    def counted(*place: Any) -> float | None:
        calls.append(None)
        return distance(*place)

    connection.create_function("distance", 4, counted, deterministic=True)
    connection.execute(
        "CREATE TABLE places (id INTEGER PRIMARY KEY, name TEXT, lat REAL, lon REAL)"
    )
    connection.executemany(
        "INSERT INTO places (name, lat, lon) VALUES (?, ?, ?)",
        ((f"place {n}", pick.uniform(38, 42), pick.uniform(30, 36)) for n in range(count)),
    )
    connection.execute("CREATE INDEX places_lat ON places (lat)")
    connection.commit()
    return Map(connection, calls)


def near(select: Callable[..., list[Any]]) -> Callable[[Map], Near]:
    def run(where: Map) -> Near:
        where.calls.clear()
        rows = select(
            where.connection,
            "places",
            ("id", "name"),
            exact=EXACT,
            implied=IMPLIED,
            order_by="id",
            parameters=HERE,
        )
        return Near(rows, len(where.calls))

    return run


def _close(where: Map) -> None:
    where.connection.close()


SUITE = Suite(
    technique="database.implied_condition",
    variants=(
        Variant("function alone", near(baseline.with_implied), setup=open_map, teardown=_close),
        Variant("with a band", near(optimized.with_implied), setup=open_map, teardown=_close),
    ),
    datasets={"small": lambda: 4_000, "medium": lambda: 40_000, "large": lambda: 200_000},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda found: {"function_calls": found.calls},
    notes="places spread over four degrees of latitude",
)
