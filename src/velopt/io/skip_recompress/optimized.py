"""Pass a compressed body on as it is when the client can read it, instead of packing it anew.

A relay that unpacks an answer and packs it again spends far more on that than on everything else
it does, only to arrive at the same content. The client says in ``Accept-Encoding`` what it can
read. If that covers the body, the bytes and their header can go straight through.
"""

from __future__ import annotations

import zlib
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass

_BLOCK = 1 << 16
#: Headers that describe the encoded bytes and are wrong for the decoded ones.
_OF_THE_BYTES = frozenset(
    {"content-encoding", "content-length", "content-md5", "content-digest", "accept-ranges"}
)


class RelayError(ValueError):
    """The body cannot be given to this client: unknown encoding, damaged, or only a range."""


@dataclass(frozen=True)
class Relayed:
    """What to send on. ``decoded`` tells whether the body had to be unpacked."""

    headers: dict[str, str]
    body: Iterator[bytes]
    decoded: bool


def accepts_encoding(accept_encoding: str | None, coding: str) -> bool:
    """Whether an ``Accept-Encoding`` header allows ``coding``, with ``*`` and ``q=0`` respected.

    Without a header the answer is no. The standard allows anything then, but clients that send
    none are mostly those that cannot unpack.
    """
    allowed: dict[str, bool] = {}
    for part in (accept_encoding or "").lower().split(","):
        name, *parameters = (piece.strip() for piece in part.split(";"))
        weight = next((p[2:] for p in parameters if p.startswith("q=")), "1")
        allowed[name.removeprefix("x-")] = bool(weight.strip("0."))
    return allowed.get(coding.lower().removeprefix("x-"), allowed.get("*", False))


def relay_encoded(
    headers: Mapping[str, str],
    body: bytes | Iterable[bytes],
    accept_encoding: str | None,
    *,
    decoders: Mapping[str, Callable[[Iterable[bytes]], Iterator[bytes]]] | None = None,
) -> Relayed:
    """Prepare an answer from upstream for a client that sent ``accept_encoding``.

    If the client accepts every coding named in ``Content-Encoding``, known here or not, the body
    passes untouched. Otherwise it is unpacked piece by piece and the headers are corrected: those
    that describe the packed bytes are dropped and a strong ``ETag`` becomes a weak one.
    ``decoders`` adds codings to gzip and deflate; each takes and returns pieces of bytes.

    Raises :class:`RelayError` at once for a coding that neither side can unpack and for a range
    of a packed body, and while the body is read when it is damaged or cut.
    """
    body = (body,) if isinstance(body, bytes) else body
    names = {name.lower(): value for name, value in headers.items()}
    codings = [c.strip().lower() for c in names.get("content-encoding", "").split(",")]
    codings = [coding for coding in codings if coding and coding != "identity"]
    if not codings:
        return Relayed(dict(headers), iter(body), decoded=False)
    vary = names.get("vary", "")
    if "*" not in vary and "accept-encoding" not in vary.lower():
        vary = f"{vary}, Accept-Encoding".removeprefix(", ")
    kept = {name: value for name, value in headers.items() if name.lower() != "vary"}
    if all(accepts_encoding(accept_encoding, coding) for coding in codings):
        return Relayed({**kept, "Vary": vary}, iter(body), decoded=False)

    known = {"gzip": _gunzip, "x-gzip": _gunzip, "deflate": _inflate, **(decoders or {})}
    unknown = [coding for coding in codings if coding not in known]
    if unknown:
        raise RelayError(f"the client does not accept {unknown[0]!r} and it is unknown here")
    if "content-range" in names:
        raise RelayError("a range of a packed body cannot be unpacked")
    for coding in reversed(codings):
        body = known[coding](body)
    plain = {name: value for name, value in kept.items() if name.lower() not in _OF_THE_BYTES}
    for name, value in plain.items():
        if name.lower() == "etag" and not value.startswith("W/"):
            plain[name] = f"W/{value}"
    return Relayed({**plain, "Vary": vary}, iter(body), decoded=True)


def _gunzip(pieces: Iterable[bytes]) -> Iterator[bytes]:
    return _unpack(pieces, lambda start: zlib.decompressobj(wbits=31), several=True)


def _inflate(pieces: Iterable[bytes]) -> Iterator[bytes]:
    """``deflate`` should have a zlib header; some servers leave it out."""

    def engine(start: bytes) -> zlib._Decompress:
        framed = start[0] & 15 == 8 and int.from_bytes(start, "big") % 31 == 0
        return zlib.decompressobj(wbits=15 if framed else -15)

    return _unpack(pieces, engine, several=False)


def _unpack(
    pieces: Iterable[bytes], new: Callable[[bytes], zlib._Decompress], *, several: bool
) -> Iterator[bytes]:
    """Unpack in blocks, so that a small body that grows enormously never fills the memory."""
    engine: zlib._Decompress | None = None
    waiting, ended = b"", False
    for piece in pieces:
        waiting += piece
        while waiting:
            if engine is None:
                if ended:
                    waiting = waiting.lstrip(b"\0")  # gzip allows zeros after its end
                if len(waiting) < 2:
                    break
                engine = new(waiting[:2])
            try:
                plain = engine.decompress(waiting, _BLOCK)
            except zlib.error as error:
                raise RelayError(f"the packed body is damaged: {error}") from error
            if plain:
                yield plain
            waiting = engine.unconsumed_tail
            if engine.eof:
                if not several:
                    return
                waiting, engine, ended = engine.unused_data, None, True
    if engine is not None:
        plain = engine.flush()  # it may still hold a little after the last piece
        if plain:
            yield plain
    if waiting or (engine is not None and not engine.eof):
        raise RelayError("the packed body was cut")
