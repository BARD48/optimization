"""A search function that uses the index in spite of row-level security.

PostgreSQL applies the condition of a policy before any operator that is not known to be free of
leaks, and text search and similarity operators are not. An index on such an operator is then
useless: every search reads the whole table. The function made here runs with the rights of the
table's owner, for whom the index works, and applies the policy's own condition to what it finds.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any, LiteralString

import psycopg
from psycopg import sql

_TABLE = """
SELECT n.nspname, c.relname, pg_get_userbyid(c.relowner), c.relforcerowsecurity, c.relrowsecurity
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.oid = to_regclass(%s)"""

_POLICIES = """
SELECT pg_get_expr(polqual, polrelid), polpermissive,
       polroles = '{0}' OR EXISTS (
           SELECT 1 FROM unnest(polroles) AS r WHERE r <> 0 AND pg_has_role(%s, r, 'USAGE'))
FROM pg_policy WHERE polrelid = %s::regclass AND polcmd IN ('r', '*')"""

_COLUMNS = """
SELECT attname, format_type(atttypid, atttypmod),
       has_column_privilege(%s, attrelid, attnum, 'SELECT')
FROM pg_attribute WHERE attrelid = %s::regclass AND attnum > 0 AND NOT attisdropped"""

# The body is parsed now and bound to these very tables, functions and operators; the fixed
# search_path is for what they call. A caller cannot slip in objects of the same name.
_FUNCTION = """
CREATE FUNCTION {name} (wanted {argument}) RETURNS TABLE ({returns})
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
BEGIN ATOMIC
    SELECT {columns} FROM {table}
    WHERE {match} {operator} wanted
      AND coalesce(current_setting({identity}, true), '') <> ''
      AND ({visible});
END"""

_QUOTED = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*"(?!\()""")
_CURRENT_USER = re.compile(r"current_user|current_role|\buser\b", re.IGNORECASE)


def create_policy_search(
    connection: psycopg.Connection[Any],
    name: str,
    table: str,
    *,
    columns: Sequence[str],
    match_column: str,
    identity: str,
    role: str,
    operator: LiteralString = "OPERATOR(pg_catalog.@@)",
    argument: LiteralString = "pg_catalog.tsquery",
) -> None:
    """Create ``name(wanted)`` in the schema of ``table``; it returns ``columns`` of the matches.

    A row is returned if ``match_column operator wanted`` holds and the table's policy lets the
    caller see it. The condition is read from the policy, so it is the same one; **create the
    function again whenever the policy changes**, in the same transaction. ``identity`` is the
    setting that says who asks, such as ``app.tenant``. Without it there are no rows, whatever
    the policy says. Only ``role`` may call the function, besides the table's owner.

    ``operator`` and ``argument`` are SQL and must come from the program; an operator outside
    ``pg_catalog`` must name its schema. An existing function of that name and argument is
    replaced. Run it as the table's owner or as a superuser.

    Raises ``ValueError`` when the function could show other rows or columns than the table
    does: the table has no policy or several, the policy asks for the current user (inside the
    function that is the owner), ``role`` may not read a column, or the owner is subject to the
    policy as well (``FORCE ROW LEVEL SECURITY``), which would leave the index unused.
    """
    given = sql.Identifier(*table.split(".")).as_string(connection)
    with connection.transaction():
        found = connection.execute(_TABLE, (given,)).fetchone()
        if found is None:
            raise ValueError(f"there is no table {table}")
        schema, relation, owner, forced, enabled = found
        if not enabled or forced:
            raise ValueError(f"{table} must have row-level security, and not FORCE it")
        qualified = sql.Identifier(schema, relation)
        # From here on the server writes every name that is not its own with its schema.
        before = connection.execute(
            "SELECT current_setting('search_path'), set_config('search_path', 'pg_catalog', true)"
        ).fetchone()
        visible = _condition(connection, qualified.as_string(connection), role)
        types = _types(connection, qualified.as_string(connection), role, columns)
        function = sql.Identifier(schema, name)
        signature = sql.SQL("{}({})").format(function, sql.SQL(argument))
        connection.execute(sql.SQL("DROP FUNCTION IF EXISTS {}").format(signature))
        connection.execute(
            sql.SQL(_FUNCTION).format(
                name=function,
                argument=sql.SQL(argument),
                returns=sql.SQL(", ").join(
                    sql.SQL("{} {}").format(sql.Identifier(column), sql.SQL(kind))
                    for column, kind in types
                ),
                columns=sql.SQL(", ").join(sql.Identifier(relation, c) for c in columns),
                table=qualified,
                match=sql.Identifier(relation, match_column),
                operator=sql.SQL(operator),
                identity=sql.Literal(identity),
                visible=sql.SQL(visible),
            )
        )
        for statement in (
            "ALTER FUNCTION {function} OWNER TO {owner}",
            "REVOKE ALL ON FUNCTION {function} FROM PUBLIC",
            "GRANT EXECUTE ON FUNCTION {function} TO {role}",
        ):
            connection.execute(
                sql.SQL(statement).format(
                    function=signature, owner=sql.Identifier(owner), role=sql.Identifier(role)
                )
            )
        connection.execute(
            "SELECT set_config('search_path', %s, true)", (before[0] if before else "",)
        )


def _condition(connection: psycopg.Connection[Any], table: str, role: str) -> Any:
    """The one condition that decides for ``role`` which rows of the table can be read."""
    policies = connection.execute(_POLICIES, (role, table)).fetchall()
    if len(policies) != 1:
        raise ValueError(f"{table} has {len(policies)} policies for reading; one is supported")
    text, permissive, applies = policies[0]
    if text is None or not permissive or not applies:
        raise ValueError(f"the policy of {table} does not let {role} read anything")
    if _CURRENT_USER.search(_QUOTED.sub(" ", text)):
        raise ValueError(f"the policy of {table} depends on the current user: {text}")
    return text


def _types(
    connection: psycopg.Connection[Any], table: str, role: str, columns: Sequence[str]
) -> list[tuple[str, Any]]:
    known = {name: (kind, may) for name, kind, may in connection.execute(_COLUMNS, (role, table))}
    if not columns or len(set(columns)) != len(columns) or not known.keys() >= set(columns):
        raise ValueError(f"columns must be different columns of {table}")
    hidden = [column for column in columns if not known[column][1]]
    if hidden:
        raise ValueError(f"{role} may not read {', '.join(hidden)} of {table}")
    return [(column, known[column][0]) for column in columns]
