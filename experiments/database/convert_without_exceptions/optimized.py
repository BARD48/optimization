"""Ask first whether a text is a valid value, and convert it only then.

In PL/pgSQL an error can be caught only by a block that is a subtransaction. A conversion function
with such a block starts and ends one for every row, and a bad value costs a complete error with
its message. ``pg_input_is_valid`` (PostgreSQL 16) answers the question without an error.
"""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg import sql

# PL/pgSQL and not SQL: a function in SQL can be inlined, and then the planner converts a constant
# argument before the condition is looked at, which is the error this function should prevent.
_FUNCTION = """
CREATE OR REPLACE FUNCTION {name}(value text) RETURNS {type}
LANGUAGE plpgsql STABLE PARALLEL SAFE AS $body$
BEGIN
    IF pg_input_is_valid(value, {text}) THEN
        RETURN value::{type};
    END IF;
    RETURN NULL;
END
$body$"""


def create_converter(connection: psycopg.Connection[Any], name: str, type_name: str) -> None:
    """Create ``name(text)``, which returns the value as ``type_name`` or NULL.

    ``type_name`` is a built-in type without length or precision, such as ``numeric``, ``date``
    or ``integer[]``. ``name`` may be ``schema.name``. A function that exists with this name and
    result is replaced.
    """
    row = connection.execute("SELECT to_regtype(%s)::text", (type_name,)).fetchone()
    if "(" in type_name or row is None or row[0] is None:
        raise ValueError(f"no type without length or precision: {type_name!r}")
    # The name comes from the server, which quotes it where that is needed.
    connection.execute(
        sql.SQL(_FUNCTION).format(
            name=sql.Identifier(*name.split(".")), type=sql.SQL(row[0]), text=sql.Literal(row[0])
        )
    )
