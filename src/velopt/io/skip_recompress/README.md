# Relay compressed bodies without repacking

`io.skip_recompress`

## Problem

A proxy, a cache or a gateway fetches an answer. Its HTTP client unpacks the body, and its HTTP
server packs it again for the client. Nothing has changed in between, but the relay spends most of
its processor time on it.

## When to use it

- Your service passes answers on without looking into them.
- Upstream compresses, or you store bodies compressed.

## Approach

Leave the body as it came. If the client accepts its encoding, send the same bytes with the same
`Content-Encoding`. Unpack only for the few clients that do not.

## Baseline implementation

[baseline.py](baseline.py) unpacks every body and packs it again when the client accepts gzip.

## Optimized implementation

[optimized.py](optimized.py):

1. `accepts_encoding` reads `Accept-Encoding` with its weights: `gzip;q=0` is a no, `*` stands for
   the rest.
2. `relay_encoded` compares it with the `Content-Encoding` from upstream, which may name several.
   If all are accepted, body and headers pass untouched, also for encodings unknown here.
3. Otherwise it unpacks piece by piece with `zlib`, in blocks of limited size. It drops the headers
   that describe the packed bytes, among them `Content-Length`, and makes a strong `ETag` weak.
4. In both cases it adds `Vary: Accept-Encoding`, so that a cache behind it does not mix the two.
5. If nobody can unpack the encoding, it raises `RelayError` before anything is sent.

## Usage

```python
import gzip

from velopt.io import relay_encoded

packed = gzip.compress(b"hello " * 100)
upstream = {"Content-Type": "text/plain", "Content-Encoding": "gzip"}
for client in ("gzip, br", "identity"):
    relayed = relay_encoded(upstream, [packed], client)
    size = len(b"".join(relayed.body))
    print(client, relayed.headers.get("Content-Encoding"), size == len(packed))
```

Your HTTP client must hand out the raw body. `http.client` always does; others have a switch for it
or a method such as `iter_raw`. Pass the client's `Accept-Encoding` on to upstream, or ask for gzip.

Other encodings can be added: `decoders={"br": function}`, where the function takes and returns an
iterable of `bytes`.

## Benchmark

```bash
velopt bench io.skip_recompress --quick
```

A compressed answer is relayed to four clients, one of which accepts no compression. What each
receives is unpacked according to its header and compared.

## Time complexity

O(1) for the decision; the bytes pass untouched. For a client that needs it, one unpacking of
O(n). The baseline unpacks and packs for everyone.

## Space complexity

One piece at a time, or one block of 64 KiB while unpacking. The baseline holds the whole body.

## Trade-offs

- If you must look into the body or change it, it has to be unpacked anyway.
- You send what upstream chose. If it compresses poorly and your lines are slow, packing better
  once and keeping the result can be worth it.
- A body that comes without compression is not compressed here.

## Limitations

- gzip and deflate are built in; anything else passes, or needs a decoder from you.
- A client that sends no `Accept-Encoding` gets the unpacked body, although the standard would
  allow any.
- Damage in a body that passes through is not noticed. While unpacking it raises `RelayError` in
  the middle of the answer; cut the connection then.
- A range (`Content-Range`) of a packed body cannot be unpacked and is refused.
- Unpacking may turn a small body into a huge one. The memory stays small, the traffic does not:
  limit it if you do not trust upstream.
- `RelayError` is a `ValueError`. Plain functions and generators without state; safe for threads.
  For async bodies use only `accepts_encoding` and pass the bytes on yourself.

## Tests

`tests/io/skip_recompress` covers the header with weights and wildcards, untouched bytes, every way
to cut a packed body into pieces, several gzip members, both kinds of deflate, stacked encodings,
damaged and cut bodies, the corrected headers and unknown encodings.
