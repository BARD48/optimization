"""Write the synthetic data sets to files, or check that this machine makes the same ones.

python benchmarks/datasets/export.py FOLDER     # write them, to look at or to use elsewhere
python benchmarks/datasets/export.py --check    # compare with checksums.json
python benchmarks/datasets/export.py --update   # after a deliberate change of the generators
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Callable
from pathlib import Path

from velopt.bench import data

CHECKSUMS = Path(__file__).with_name("checksums.json")


def _json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode()


DATASETS: dict[str, Callable[[], bytes]] = {
    "words-10000.json": lambda: _json(data.words(10_000)),
    "text-10000.txt": lambda: data.text(10_000).encode(),
    "records-2000.json": lambda: _json(data.records(2_000)),
    "vectors-64x256.json": lambda: _json(data.vectors(64, 256)),
    "vector-answer-64x256.json": lambda: data.vector_answer(64, 256),
    "page-text-640x480.rgb": lambda: data.raw_image("text", 640, 480).pixels,
    "page-scan-640x480.gray": lambda: data.raw_image("scan", 640, 480, "L").pixels,
    "page-photo-640x480.rgba": lambda: data.raw_image("photo", 640, 480, "RGBA").pixels,
}


def checksums() -> dict[str, str]:
    return {name: hashlib.sha256(make()).hexdigest() for name, make in DATASETS.items()}


def main(argv: list[str]) -> int:
    if argv == ["--check"]:
        wanted = json.loads(CHECKSUMS.read_text(encoding="utf-8"))
        found = checksums()
        different = sorted(name for name in wanted | found if wanted.get(name) != found.get(name))
        print(
            f"different: {', '.join(different)}" if different else f"{len(found)} data sets match"
        )
        return 1 if different else 0
    if argv == ["--update"]:
        CHECKSUMS.write_text(json.dumps(checksums(), indent=1) + "\n", "utf-8", newline="\n")
        return 0
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 2
    folder = Path(argv[0])
    folder.mkdir(parents=True, exist_ok=True)
    for name, make in DATASETS.items():
        size = (folder / name).write_bytes(make())
        print(f"{name}: {size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
