"""Relay one compressed answer to three different clients."""

from __future__ import annotations

import gzip

from velopt.io.skip_recompress import relay_encoded


def main() -> None:
    content = b"the same content for everyone " * 1000
    packed = gzip.compress(content, mtime=0)
    headers = {"Content-Encoding": "gzip", "Content-Length": str(len(packed)), "ETag": '"v1"'}
    print(f"upstream sends {len(packed)} bytes of gzip")
    for client in ("gzip, br", "gzip;q=0, identity", None):
        relayed = relay_encoded(headers, [packed], client)
        body = b"".join(relayed.body)
        same = body == packed if not relayed.decoded else body == content
        print(f"client accepts {client!r}: unpacked {relayed.decoded}, {len(body):,} bytes")
        print(f"  right content: {same}, headers: {relayed.headers}")


if __name__ == "__main__":
    main()
