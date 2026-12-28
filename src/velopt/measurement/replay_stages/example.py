"""Choose a cut-off for a last step without paying for the first step again and again."""

from __future__ import annotations

import random
import tempfile
from typing import Any

from velopt.measurement.replay_stages import StageRecorder


def main() -> None:
    noise = random.Random(7)

    def search(question: str) -> list[dict[str, Any]]:
        """A search whose scores change a little from call to call, as remote ones do."""
        return [{"id": n, "score": 1 / (n + 1) + noise.gauss(0, 0.05)} for n in range(6)]

    questions = [f"question {n}" for n in range(30)]
    with tempfile.TemporaryDirectory() as folder:
        recorder = StageRecorder(folder)
        for cut in (0.1, 0.2, 0.3):
            found = recorder.outputs("search", "v1", questions, search)
            kept = sum(hit["score"] >= cut for hits in found for hit in hits)
            print(
                f"cut-off {cut}: {kept / len(questions):.2f} hits a question"
                f"   (searches so far: {recorder.computed})"
            )
        recorder.outputs("search", "v2", questions, search)
        print(f"another version of the search is recorded anew: {recorder.computed} searches")

        path = recorder.path("search", "v1", questions)
        path.write_bytes(path.read_bytes()[:-200])
        recorder.outputs("search", "v1", questions, search)
        print(f"recordings found damaged and made again: {recorder.damaged}")


if __name__ == "__main__":
    main()
