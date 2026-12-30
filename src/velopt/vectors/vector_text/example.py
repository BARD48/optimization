"""Write vectors for a text column, exactly and with six decimals."""

from __future__ import annotations

import time

from velopt.bench.data import vectors
from velopt.vectors.vector_text import baseline, vector_text


def main() -> None:
    print(vector_text([0.1, -0.0, 1e-7, 3, 1e22]))
    print(vector_text([0.1, -0.0, 1e-7, 3, 1e22], decimals=6))
    batch = vectors(100, 1024)
    for decimals in (6, None):
        start = time.perf_counter()
        usual = [baseline.vector_text(vector, decimals=decimals) for vector in batch]
        middle = time.perf_counter()
        texts = [vector_text(vector, decimals=decimals) for vector in batch]
        end = time.perf_counter()
        print(f"decimals={decimals}: 100 vectors of 1024 components, same text: {usual == texts}")
        print(f"  a string for each component: {(middle - start) * 1000:6.1f} ms")
        print(f"  one template:                {(end - middle) * 1000:6.1f} ms")
    try:
        vector_text([1.0, float("nan")])
    except ValueError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
