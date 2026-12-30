"""Convert and catch the error."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg import sql

_FUNCTION = """
CREATE OR REPLACE FUNCTION {name}(value text) RETURNS {type}
LANGUAGE plpgsql STABLE PARALLEL RESTRICTED AS $body$
BEGIN
    RETURN value::{type};
EXCEPTION WHEN data_exception THEN  -- a whole class of errors: no number, too large, ...
    RETURN NULL;
END
$body$"""


def create_converter(connection: psycopg.Connection[Any], name: str, type_name: str) -> None:
    """Create ``name(text)``, which returns the value as ``type_name`` or NULL.

    A block with ``EXCEPTION`` is a subtransaction, and there is one for every row.
    """
    row = connection.execute("SELECT to_regtype(%s)::text", (type_name,)).fetchone()
    if "(" in type_name or row is None or row[0] is None:
        raise ValueError(f"no type without length or precision: {type_name!r}")
    connection.execute(
        sql.SQL(_FUNCTION).format(name=sql.Identifier(*name.split(".")), type=sql.SQL(row[0]))
    )
