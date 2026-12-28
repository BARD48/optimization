"""Three nightly runs over the same files, then a larger limit."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.reliability.remember_refused import RefusalMemory, Refused


def main() -> None:
    files = {"a.txt": 10, "video.mp4": 5_000, "b.txt": 20}
    network = iter([True, False, True, True])  # the second fetch of b.txt loses its connection

    def night(title: str, limit: int, path: Path) -> None:
        print(f"{title} (limit {limit})")
        with RefusalMemory(path, {"max_bytes": limit}) as memory:
            for name, size in files.items():

                def fetch(name: str = name, size: int = size) -> int:
                    if name == "b.txt" and not next(network):
                        raise ConnectionError("lost")
                    if size > limit:
                        raise Refused(f"{size} bytes are too many")
                    return size

                try:
                    print(f"  {name}: fetched {memory.attempt(name, f'size {size}', fetch)} bytes")
                except Refused as refusal:
                    how = "skipped, known" if refusal.remembered else "fetched and refused"
                    print(f"  {name}: {how}: {refusal.reason}")
                except ConnectionError as error:
                    print(f"  {name}: {error}, will be tried again")

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "refused.json"
        night("first night", 1_000, path)
        night("second night", 1_000, path)
        night("third night", 10_000, path)


if __name__ == "__main__":
    main()
