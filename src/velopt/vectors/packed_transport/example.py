"""The size of the same vectors in each form, and what each keeps."""

from __future__ import annotations

from velopt.bench.data import vectors
from velopt.vectors.packed_transport import baseline, pack_vectors, unpack_vectors
from velopt.vectors.packed_transport.optimized import KINDS


def main() -> None:
    batch = vectors(20, 1024)
    text = baseline.pack_vectors(batch)
    print("20 vectors of 1024 components")
    print(f"{'JSON text':12} {len(text):>9,} bytes, largest error 0")
    for kind in KINDS:
        payload = pack_vectors(batch, kind=kind)
        back = unpack_vectors(payload, count=20, dims=1024)
        error = max(
            abs(a - b) for x, y in zip(batch, back, strict=True) for a, b in zip(x, y, strict=True)
        )
        print(f"{kind:12} {len(payload):>9,} bytes, largest error {error:.1g}")
    encoded = pack_vectors(batch, as_text=True)
    print(f"{'f4 as text':12} {len(encoded):>9,} bytes, begins with {encoded[:16]!r}")
    payload = pack_vectors(batch)
    for name, broken in (("cut", payload[:-1]), ("longer", payload + b"\0"), ("other", text)):
        try:
            unpack_vectors(broken)
        except ValueError as error:
            print(f"{name}: {error}")


if __name__ == "__main__":
    main()
