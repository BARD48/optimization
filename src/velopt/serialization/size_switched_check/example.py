"""An upload of JSON lines: good, broken, and too large for memory. One function for all."""

from __future__ import annotations

import io
import json

from velopt.serialization.size_switched_check import check_lines


def needs_a_name(value: object) -> str | None:
    return None if isinstance(value, dict) and "name" in value else "no name"


def main() -> None:
    rows = [json.dumps({"name": f"row {number}", "size": number}) for number in range(1000)]
    broken = [*rows[:700], '{"name": "row 700", "size": }', *rows[701:]]
    nameless = [*rows[:3], '{"size": 3}', *rows[4:]]
    for title, lines in (("good", rows), ("broken", broken), ("nameless", nameless)):
        upload = "\n".join(lines).encode()
        small = check_lines(io.BytesIO(upload), check=needs_a_name)
        large = check_lines(io.BytesIO(upload), check=needs_a_name, whole_below=1000)
        print(f"{title}: {small}")
        print(f"  the same when read as a stream: {small == large}")


if __name__ == "__main__":
    main()
