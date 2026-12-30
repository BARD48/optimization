"""Links that let a client fetch or store one file directly, for a short time.

The application decides who may do what. It does not have to carry the bytes: it signs a link for
exactly one method, one object and a few minutes, and the store checks the signature. Application
and store share a key and need no conversation.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

_SHORTEST_KEY = 16
_UPLOADS = ("PUT", "POST")


class LinkRefused(Exception):
    """The request does not match a valid link.

    ``reason`` is ``malformed``, ``signature`` (forged, altered, or made for another method,
    object or key), ``expired``, ``size`` or ``type``. It is meant for the log of the store. Tell
    the client no more than "forbidden".
    """

    def __init__(self, reason: str) -> None:
        super().__init__(f"link refused: {reason}")
        self.reason = reason


@dataclass(frozen=True)
class Grant:
    """What a valid link allows. ``name`` is the object, decoded."""

    method: str
    name: str
    expires: int
    key_id: str
    max_bytes: int | None = None
    content_type: str | None = None


def sign_link(
    base: str,
    name: str,
    *,
    key_id: str,
    key: bytes,
    method: str = "GET",
    lifetime: float = 300,
    max_bytes: int | None = None,
    content_type: str | None = None,
    clock: Callable[[], float] = time.time,
) -> str:
    """Return the address at which ``name`` may be used with ``method`` for ``lifetime`` seconds.

    ``base`` is the address of the store. ``max_bytes`` and ``content_type`` limit an upload.

    **A link cannot be taken back.** Whoever has it may use it, as often as they like, until it
    expires; the lifetime is also how long it takes to withdraw a permission. Only removing the
    key from the store ends its links early, all of them at once.

    Raises ``ValueError`` for a short key and for names that a file system or a proxy could read
    in another way: empty parts, ``.``, ``..``, backslashes and control characters.
    """
    if not (method.isascii() and method.isalpha() and method.isupper()):
        raise ValueError("method must be the name of an HTTP method in capital letters")
    if not (math.isfinite(lifetime) and lifetime > 0):
        raise ValueError("lifetime must be a positive number of seconds")
    if max_bytes is not None and max_bytes < 0:
        raise ValueError("max_bytes must not be negative")
    if method not in _UPLOADS and not (max_bytes is None and content_type is None):
        raise ValueError(f"max_bytes and content_type limit an upload, not {method}")
    if content_type is not None and not content_type.isprintable():
        raise ValueError("content_type holds control characters")
    parts = urlsplit(base)
    if parts.query or parts.fragment:
        raise ValueError("base must not have a query or a fragment")
    _check_key(key_id, key)
    _check_name(name)
    path = quote(unquote(parts.path).rstrip("/")) + "/" + quote(name)
    grant = Grant(
        method, name, math.ceil(clock() + lifetime), key_id, max_bytes, content_type or None
    )
    origin = f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""
    return origin + _signed(key, path, grant)


def check_link(
    method: str,
    target: str,
    *,
    keys: Mapping[str, bytes],
    prefix: str = "/",
    size: int | None = None,
    content_type: str | None = None,
    clock: Callable[[], float] = time.time,
) -> Grant:
    """Return what the link allows, or raise :class:`LinkRefused`.

    ``method`` and ``target`` (path and query) must be passed exactly as the request had them.
    ``keys`` maps key ids to keys. To change a key, add the new one here, then sign with it, and
    remove the old one when its last link has expired. ``prefix`` is the path of the store's
    ``base`` and is taken off the name. For an upload, pass the declared ``size`` and
    ``content_type`` of the request, and never read more bytes than were declared.
    """
    path, _, query = target.partition("?")
    prefix = prefix.rstrip("/") + "/"
    try:
        if not target.isascii():
            raise ValueError("an address is ASCII")
        fields = dict(parse_qsl(query, strict_parsing=True, max_num_fields=5))
        grant = Grant(
            method,
            unquote(path.removeprefix(prefix), errors="strict"),
            int(fields["expires"]),
            fields["key"],
            int(fields["max"]) if "max" in fields else None,
            fields.get("type"),
        )
    except (KeyError, ValueError):
        raise LinkRefused("malformed") from None
    key = keys.get(grant.key_id)
    if key is None or not path.startswith(prefix):
        raise LinkRefused("signature")
    _check_key(grant.key_id, key)
    # The link is built again from what was understood, so every byte of it has to be the same:
    # another spelling, a field too many or one that is repeated cannot pass.
    if not hmac.compare_digest(_signed(key, path, grant).encode(), target.encode()):
        raise LinkRefused("signature")
    if clock() >= grant.expires:
        raise LinkRefused("expired")
    if grant.max_bytes is not None and (size is None or not 0 <= size <= grant.max_bytes):
        raise LinkRefused("size")
    given = (content_type or "").strip().lower()
    if grant.content_type is not None and given != grant.content_type.strip().lower():
        raise LinkRefused("type")
    return grant


def _signed(key: bytes, path: str, grant: Grant) -> str:
    """Path, limits and signature. Path and query are percent-encoded, so no field can hold a
    line break or run into the next one."""
    fields: dict[str, str | int] = {"expires": grant.expires, "key": grant.key_id}
    if grant.max_bytes is not None:
        fields["max"] = grant.max_bytes
    if grant.content_type is not None:
        fields["type"] = grant.content_type
    target = f"{path}?{urlencode(fields)}"
    signature = hmac.new(key, f"{grant.method}\n{target}".encode(), hashlib.sha256).hexdigest()
    return f"{target}&signature={signature}"


def _check_key(key_id: str, key: bytes) -> None:
    if not key_id or len(key) < _SHORTEST_KEY:
        raise ValueError(f"a key needs an id and at least {_SHORTEST_KEY} random bytes")


def _check_name(name: str) -> None:
    unclear = any(part in ("", ".", "..") for part in name.split("/"))
    if unclear or "\\" in name or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise ValueError(f"{name!r} is not a clear name for an object")
