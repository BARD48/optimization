"""Split a buffer into frames, and carry an unfinished one over to the next read."""

from __future__ import annotations

from velopt.memory.zero_copy_slices import IncompleteFrame, iter_frames, iter_views


def _frame(body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + body


def main() -> None:
    stream = b"".join(_frame(body) for body in (b"first", b"", b"a longer third frame"))
    print("frames:", [bytes(view) for view in iter_frames(stream)])

    received = stream[:-6]  # the network has not delivered everything yet
    try:
        for view in iter_frames(received):
            print(f"complete: {len(view)} bytes")
    except IncompleteFrame as cut:
        print(f"stopped: {cut}")
        received = received[cut.offset :] + stream[-6:]
    print("after the next read:", [bytes(view) for view in iter_frames(received)])

    views = list(iter_views(stream, 10))
    print("windows of 10:", [len(view) for view in views], "same memory:", views[0].obj is stream)


if __name__ == "__main__":
    main()
