"""Replace a small index three times: well, with a refused version, and with a failing build."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.reliability.atomic_swap import NotVerified, build_and_swap


def main() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        index = Path(temporary) / "index"

        def show(title: str) -> None:
            files = {path.name: path.read_text() for path in sorted(index.iterdir())}
            others = len(list(index.parent.iterdir())) - 1
            print(f"{title:<22} {files}, left behind: {others}")

        def build(*lines: str) -> None:
            def write(folder: Path) -> None:
                folder.mkdir()
                for number, line in enumerate(lines):
                    if line == "broken":
                        raise ValueError("cannot read the source")
                    (folder / f"part-{number}").write_text(line)

            build_and_swap(index, write, lambda folder: any(folder.iterdir()))

        build("one", "two")
        show("first version")
        build("one", "two", "three")
        show("second version")
        try:
            build()
        except NotVerified as error:
            print(f"refused: {str(error).split(' of ')[0]}")
        try:
            build("one", "broken")
        except ValueError as error:
            print(f"failed: {error}")
        show("still the second")


if __name__ == "__main__":
    main()
