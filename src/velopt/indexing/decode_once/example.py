"""Count how often a record is unpacked for a query of three terms."""

from __future__ import annotations

import json
import zlib

from velopt.indexing.decode_once import baseline, score_decoded


def main() -> None:
    records = {
        "soup": {"water": 0.9, "salt": 0.2, "leek": 0.7},
        "bread": {"flour": 0.9, "water": 0.5, "salt": 0.1},
        "tea": {"water": 1.0, "leaf": 0.4},
    }
    packed = [(name, zlib.compress(json.dumps(item).encode())) for name, item in records.items()]
    query = {"water": 1.0, "salt": 2.0, "flour": 0.5}
    unpacked: list[int] = []

    def decode(data: bytes) -> dict[str, float]:
        unpacked.append(len(data))
        return json.loads(zlib.decompress(data))

    usual = baseline.score_each_term(query, packed, decode)
    print(f"for each term: {len(unpacked)} records unpacked")
    unpacked.clear()
    quick = score_decoded(query, packed, decode)
    print(f"once:          {len(unpacked)} records unpacked")
    print(f"scores: {[(name, round(score, 2)) for name, score in quick]}, same: {usual == quick}")


if __name__ == "__main__":
    main()
