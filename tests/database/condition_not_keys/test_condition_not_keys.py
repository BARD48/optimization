import json
import random
import sqlite3

import pytest

from velopt.database import AccessCondition, check_parity
from velopt.database._postgres import scratch, unavailable
from velopt.database.condition_not_keys import baseline
from velopt.database.condition_not_keys.example import documents

SCOPES = ["a", "b", "c", "d'; DROP TABLE doc; --", 'e"f', "ğ"]


def build(rows):
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE doc (id INTEGER PRIMARY KEY, scope TEXT, rank INTEGER)")
    connection.executemany("INSERT INTO doc VALUES (?, ?, ?)", rows)
    return connection


def random_case(seed):
    pick = random.Random(seed)
    scopes = [*SCOPES, None]
    rows = [(n, pick.choice(scopes), pick.randrange(20)) for n in range(pick.randrange(60))]
    allowed = frozenset(pick.sample(SCOPES, pick.randrange(len(SCOPES) + 1)))
    excluded = frozenset(pick.sample(range(70), pick.randrange(15)))
    return rows, AccessCondition(allowed, excluded)


def expansion(rows, condition):
    """The meaning of the condition, written out row by row."""
    return [(k, s, r) for k, s, r in rows if s is not None and condition.allows(s, k)]


@pytest.mark.parametrize("seed", range(60))
def test_the_same_set_as_the_expansion_on_random_cases(seed):
    rows, condition = random_case(seed)
    connection = build(rows)
    expected = expansion(rows, condition)
    assert check_parity(connection, "doc", condition, [row[0] for row in expected]).equal
    limit = seed % 7
    found = condition.select(connection, "doc", ["id"], order_by="rank", limit=limit)
    assert found == [(k,) for k, _, r in sorted(expected, key=lambda row: (row[2], row[0]))][:limit]
    connection.close()


@pytest.mark.parametrize("seed", range(20))
def test_rules_run_on_the_narrowed_rows(seed):
    rows, plain = random_case(seed)
    connection = build(rows)
    condition = AccessCondition(plain.scopes, plain.excluded, ("odd",))
    seen = []

    def odd(row):
        seen.append(row["id"])
        return row["rank"] % 2 == 1

    narrowed = expansion(rows, condition)
    expected = [k for k, _, r in narrowed if r % 2]
    report = check_parity(
        connection, "doc", condition, expected, rules={"odd": odd}, columns=["rank"]
    )
    assert report.equal
    assert sorted(seen) == [k for k, _, _ in narrowed]
    connection.close()


def test_a_limit_with_rules_stops_reading_when_enough_passed():
    connection = build([(n, "a", n) for n in range(100)])
    seen = []
    condition = AccessCondition(frozenset("a"), rules=("all",))
    rows = condition.select(
        connection,
        "doc",
        ["id"],
        order_by="rank",
        limit=3,
        rules={"all": lambda row: not seen.append(1)},
    )
    assert rows == [(0,), (1,), (2,)] and len(seen) == 3
    connection.close()


def test_no_scopes_is_nothing_and_never_everything():
    connection = build([(1, "a", 1), (2, None, 2)])
    empty = AccessCondition(frozenset(), frozenset({7}))
    assert empty.select(connection, "doc", ["id"], order_by="id") == []
    for style, false in (("sqlite", "0"), ("postgresql", "false")):
        assert empty.clause(style) == (false, [])
    where, _ = empty.clause("sqlite")
    assert connection.execute(f"SELECT count(*) FROM doc WHERE {where}").fetchone() == (0,)
    connection.close()


def test_a_missing_rule_and_a_bad_description_are_refused():
    connection = build([])
    with pytest.raises(ValueError, match="not given"):
        AccessCondition(frozenset("a"), rules=("secret",)).select(
            connection, "doc", ["id"], order_by="id"
        )
    for bad in ("abc", [None], [1.5]):
        with pytest.raises(ValueError):
            AccessCondition(bad)
    with pytest.raises(ValueError, match="plain"):
        AccessCondition(["a"]).select(connection, "doc; --", ["id"], order_by="id")
    with pytest.raises(ValueError, match="limit"):
        AccessCondition(["a"]).select(connection, "doc", ["id"], order_by="id", limit=-1)
    with pytest.raises(ValueError, match="style"):
        AccessCondition(["a"]).clause("oracle")
    connection.close()


def test_the_wire_form_is_complete_or_refused():
    condition = AccessCondition(frozenset("ab"), frozenset({3, 1}), ("x",))
    sent = json.loads(json.dumps(condition.as_dict()))
    assert AccessCondition.from_dict(sent) == condition
    for broken in ({}, {"scopes": ["a"]}, {**sent, "more": 1}):
        with pytest.raises(ValueError, match="exactly"):
            AccessCondition.from_dict(broken)


def test_only_values_travel_as_parameters():
    condition = AccessCondition(SCOPES, range(1000))
    for style in ("sqlite", "postgresql"):
        where, params = condition.clause(style)
        assert len(params) == 2 and "DROP" not in where and "999" not in where


def test_the_index_is_used():
    connection = documents(500)
    where, params = AccessCondition(["space-0"]).clause("sqlite")
    plan = connection.execute(f"EXPLAIN QUERY PLAN SELECT id FROM doc WHERE {where}", params)
    assert any("doc_scope" in row[-1] for row in plan.fetchall())
    connection.close()


def test_the_baseline_loses_items_at_its_cap_and_the_condition_does_not():
    connection = documents(3000)
    scopes = {"space-0", "space-1", "space-2"}
    full = baseline.search(connection, scopes, set(), limit=5, cap=10**6)
    cut = baseline.search(connection, scopes, set(), limit=5, cap=100)
    rows = AccessCondition(scopes).select(
        connection, "doc", ["id", "rank"], order_by="rank", limit=5
    )
    assert rows == full.rows != cut.rows
    assert full.keys_moved == 3000 and cut.keys_moved == 100
    connection.close()


@pytest.mark.postgres
@pytest.mark.skipif(unavailable() is not None, reason=str(unavailable()))
def test_postgresql_selects_the_same_set():
    with scratch() as place, place.connect() as connection:
        connection.execute("CREATE TABLE doc (id int PRIMARY KEY, scope text, rank int)")
        rows, _ = random_case(5)
        with connection.cursor() as cursor:
            cursor.executemany("INSERT INTO doc VALUES (%s, %s, %s)", rows)
        for seed in range(12):
            condition = random_case(seed)[1]
            expected = [k for k, _, _ in expansion(rows, condition)]
            assert check_parity(connection, "doc", condition, expected).equal
        condition = AccessCondition(SCOPES, rules=("odd",))
        found = condition.select(
            connection,
            "doc",
            ["id", "rank"],
            order_by="rank",
            limit=2,
            rules={"odd": lambda row: row["rank"] % 2 == 1},
        )
        everything = sorted((r, k) for k, _, r in expansion(rows, condition) if r % 2)
        assert found == [(k, r) for r, k in everything[:2]]
        assert AccessCondition([]).select(connection, "doc", ["id"], order_by="id") == []
