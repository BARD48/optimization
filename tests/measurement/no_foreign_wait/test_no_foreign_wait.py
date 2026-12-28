import textwrap

import pytest

from velopt.measurement.no_foreign_wait import ForeignWait, find_waits_in_transactions
from velopt.measurement.no_foreign_wait.baseline import grep_waits
from velopt.measurement.no_foreign_wait.benchmark import SUITE
from velopt.measurement.no_foreign_wait.optimized import main

IMPORTS = """\
import asyncio, time, requests as web
from time import sleep as nap
from contextlib import nullcontext
from shop.db import transaction, pool
"""


def waits(body, head="async with conn.transaction():", **options):
    """What is reported for a body inside of a transaction, by the text of the wait."""
    source = f"{IMPORTS}async def f(conn, client, lock, other):\n"
    source += textwrap.indent(f"{head}\n{textwrap.indent(textwrap.dedent(body), '    ')}", "    ")
    found = find_waits_in_transactions(source, **options)
    lines = source.splitlines()
    assert all("with" in lines[wait.transaction_line - 1] for wait in found)
    assert all(wait.what.split("(")[0] in lines[wait.line - 1] for wait in found)
    return [wait.what for wait in found]


@pytest.mark.parametrize(
    "body",
    [
        "await conn.execute('x')",
        "rows = [row async for row in conn.cursor('x')]",
        "async for row in conn.cursor('x'):\n    print(row)",
        "cur = conn.cursor()\nawait cur.execute('x')",
        "cur = await conn.cursor()\nawait cur.fetch(1)",
        "async with conn.cursor() as cur:\n    await cur.execute('x')",
        "async with conn.transaction():\n    await conn.execute('x')",
        "await (await conn.execute('x')).fetchall()",
        "await asyncio.wait_for(conn.execute('x'), 5)",
        "await asyncio.shield(asyncio.wait_for(conn.execute('x'), 5))",
        "again = conn\nawait again.execute('x')",
        "print('await client.get()')\nlen([1, 2])  # time.sleep(1)",
        "with nullcontext():\n    await conn.execute('x')",
    ],
)
def test_the_transactions_own_work_is_fine(body):
    assert waits(body) == []


@pytest.mark.parametrize(
    ("body", "found"),
    [
        ("await client.post('x')", ["client.post"]),
        ("await asyncio.sleep(1)", ["asyncio.sleep"]),
        ("await other", ["other"]),
        ("await helper(conn)", ["helper"]),
        ("await asyncio.gather(conn.execute('x'), client.get('y'))", ["asyncio.gather"]),
        ("await asyncio.wait_for(client.get('x'), 5)", ["asyncio.wait_for"]),
        ("async with lock:\n    pass", ["lock"]),
        ("async with client.stream('x') as answer:\n    pass", ["client.stream"]),
        ("async for piece in client.pieces():\n    pass", ["client.pieces"]),
        ("rows = [x async for x in client.pieces()]", ["client.pieces"]),
        ("await conn.execute(await client.get('x'))", ["client.get"]),
        ("await conn2.execute('x')", ["conn2.execute"]),
        ("time.sleep(1)", ["time.sleep"]),
        ("nap(1)", ["nap"]),
        ("web.get('x').json()", ["web.get"]),
        ("lock.acquire()", ["lock.acquire"]),
        (
            "if x:\n    try:\n        await client.get('x')\n    finally:\n        nap(1)",
            ["client.get", "nap"],
        ),
        ("conn = client\nawait conn.get('x')", ["conn.get"]),
    ],
)
def test_foreign_waits_are_found(body, found):
    assert waits(body) == found


def test_a_second_connection_is_found():
    body = "async with pool.acquire() as second:\n    await second.execute('x')"
    assert waits(body, "async with pool.acquire() as conn, conn.transaction():") == [
        "pool.acquire",
        "second.execute",
    ]
    assert waits("pool.getconn()", "with conn.transaction():") == ["pool.getconn"]
    assert waits("await conn.acquire()") == ["conn.acquire"]


@pytest.mark.parametrize(
    "head",
    [
        "async with engine.begin() as conn:",
        "async with pool.transaction() as conn:",
        "async with transaction(conn):",
        "async with transaction(client) as conn:",
        "with conn.transaction():",
        "async with await conn.transaction():",
        "async with self.conn.transaction(), other() as x:",
        "async with other(), conn.transaction(isolation='serializable'):",
    ],
)
def test_ways_to_open_a_transaction(head):
    own = "self.conn" if "self" in head else "conn"
    extra = ["other"] if head.endswith("as x:") else []
    assert waits(f"await {own}.execute('x')", head) == extra
    assert waits("await stranger.get('x')", head) == [*extra, "stranger.get"]


@pytest.mark.parametrize("setup", ["tx = conn.transaction()", "tx = await conn.begin()"])
def test_a_transaction_with_a_name(setup):
    source = f"""
async def f(conn, client):
    {setup}
    await client.get("before")
    async with tx:
        await conn.execute("x")
        await tx.rollback()
        await client.get("inside")
    await client.get("after")
"""
    assert [wait.line for wait in find_waits_in_transactions(source)] == [8]


def test_an_alias_of_the_method():
    source = """
async def f(conn, client):
    start = conn.transaction
    async with start():
        await conn.execute("x")
        await client.get("x")
"""
    assert [wait.line for wait in find_waits_in_transactions(source)] == [6]


def test_items_before_the_transaction_are_outside_and_later_ones_inside():
    before = "async with client.stream() as s, conn.transaction():"
    after = "async with conn.transaction(), client.stream() as s:"
    assert waits("pass", before) == [] and waits("pass", after) == ["client.stream"]


def test_the_end_of_the_block_is_the_end():
    source = """
async def f(conn, client):
    async with conn.transaction():
        await conn.execute("x")
    await client.get("x")
async def g(conn, client):
    await client.get("x")
"""
    assert find_waits_in_transactions(source) == []


def test_functions_defined_in_a_block_do_not_run_there():
    body = """
    async def later():
        await client.get("x")
        async with conn.transaction():
            nap(1)
    call = lambda: time.sleep(1)
    def with_default(x=web.get("x")):
        return x
    """
    assert waits(body) == ["nap", "web.get"]


def test_names_of_one_function_do_not_reach_another():
    source = """
async def f(conn):
    client = conn
async def g(conn, client):
    async with conn.transaction():
        await client.get("x")
"""
    assert [wait.line for wait in find_waits_in_transactions(source)] == [6]


def test_a_nested_transaction_of_somebody_else_is_foreign():
    body = "async with other.transaction():\n    await client.get('x')"
    assert waits(body) == ["other.transaction", "client.get"]


def test_exceptions_can_be_allowed():
    body = "await audit.write('x')\nawait auditor.write('x')\nnap(1)\nasync with lock:\n    pass"
    assert waits(body, allowed=["audit", "time.sleep", "lock"]) == ["auditor.write"]
    assert waits(body, allowed=["audit.write"])[0] == "auditor.write"


def test_other_names_for_transactions_and_blocking_calls():
    assert waits("await client.get('x')", "async with conn.unit_of_work():") == []
    options = {"transactions": ["unit_of_work"], "blocking": ["shop.db.pool.run"]}
    head = "async with conn.unit_of_work():"
    assert waits("pool.run()\nnap(1)", head, **options) == ["pool.run"]


def test_a_report_can_be_clicked():
    source = "async def f(c, x):\n    async with c.begin():\n        await x.y()\n"
    (wait,) = find_waits_in_transactions(source, "a.py")
    assert wait == ForeignWait("a.py", 3, "x.y", 2)
    assert str(wait).startswith("a.py:3: waits for x.y inside")


def test_empty_and_broken_source():
    assert find_waits_in_transactions("") == []
    with pytest.raises(SyntaxError):
        find_waits_in_transactions("def f(:")


def test_the_command(tmp_path, capsys):
    bad = "async def f(c, x):\n    async with c.begin():\n        await x.y()\n"
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "bad.py").write_text(bad)
    (tmp_path / "good.py").write_text("x = 1\n")
    assert main([str(tmp_path)]) == 1
    assert capsys.readouterr().out.count("bad.py:3:") == 1
    assert main([str(tmp_path / "good.py")]) == 0
    assert main(["--allow", "x", str(tmp_path)]) == 0
    assert main([]) == 2


def test_a_text_search_misses_and_cries_wolf():
    source = """
async with conn.transaction():
    await asyncio.sleep(1)
    await client.get("x")
    print("time.sleep")
await asyncio.sleep(1)
"""
    assert grep_waits(source) == [3, 5]
    modules = SUITE.datasets["small"]()
    search, tree = (variant.run(modules) for variant in SUITE.variants)
    assert SUITE.equivalent(search, tree)
    assert search.missed > 0 and search.false_alarms > 0
    assert (tree.missed, tree.false_alarms) == (0, 0)
