"""Convert prices in a file, and see that a bad row leaves the old result alone."""

from __future__ import annotations

import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Any

from velopt.memory.streamed_table import RowError, transform_rows


def with_tax(row: list[Any]) -> list[Any] | None:
    """Leave out what is not for sale; raise the price of the rest in place."""
    if row[2] is None:
        return None
    row[2] = (row[2] * Decimal("1.2")).quantize(Decimal("0.01"))
    return row


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder, "in.csv"), Path(folder, "out.csv")
        types = {"count": int, "price": Decimal}
        source.write_text("item,count,price\npen,3,1.50\nold pen,1,\nink,2,7.25\n,,\n,,\n")
        print("rows written:", transform_rows(source, target, types, with_tax))
        print(target.read_text(), end="")

        source.write_text("item,count,price\npen,3,1.50\nink,two,7.25\n")
        try:
            transform_rows(source, target, types, with_tax)
        except RowError as error:
            print("refused:", error)
        print("files:", sorted(path.name for path in Path(folder).iterdir()))
        print(
            "old result still there:", target.read_text().startswith("item,count,price\npen,3,1.80")
        )


if __name__ == "__main__":
    main()
