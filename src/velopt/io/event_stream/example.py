"""Cut one stream at an unlucky place and read it both ways."""

from __future__ import annotations

from velopt.io.event_stream import EventStreamParser
from velopt.io.event_stream.baseline import ChunkParser


def main() -> None:
    stream = ": hello\n\nevent: price\nid: 7\ndata: 12 €\n\ndata: two\ndata: lines\n\n".encode()
    cut = stream.index("€".encode()) + 1  # inside the letter
    chunks = [stream[:cut], stream[cut:]]
    print(f"chunks: {chunks}")
    careless = ChunkParser()
    print("each chunk by itself:")
    for chunk in chunks:
        print(f"  {careless.feed(chunk)!a}")
    parser = EventStreamParser()
    print("state kept:")
    for chunk in chunks:
        print(f"  {parser.feed(chunk)!a}")
    print(f"to continue after a break, send Last-Event-ID: {parser.last_id}")


if __name__ == "__main__":
    main()
