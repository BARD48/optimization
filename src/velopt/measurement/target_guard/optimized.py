"""Refuse to start a harmful tool unless the target proves that it may be broken.

Two things are needed: every address behind the name is a loopback one, and the target itself
returns a marker that only throwaway set-ups have. The second matters because a local port can be
a tunnel to a real system. Everything that is not understood is refused.
"""

from __future__ import annotations

import re
import socket
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, ip_address

_ADDRESS = re.compile(
    r"([a-z][a-z0-9+.-]*)://(?:\[([0-9a-f.]*:[0-9a-f:.]*)\]|([a-z0-9._-]+))(?::([1-9][0-9]{0,4}))?/?"
)
_LABEL = r"[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?"
_NAME = re.compile(rf"{_LABEL}(?:\.{_LABEL})*")
_PATH = re.compile(r"/[!-~]*")
_PORTS = {"http": 80, "https": 443}
_MOST_BYTES = 16_384
_Ip = IPv4Address | IPv6Address


class TargetRefused(PermissionError):
    """The target is not known to be disposable. The tool must not start."""


@dataclass(frozen=True)
class DisposableTarget:
    """A target that passed. Connect to ``ip``: looking ``host`` up again may lead elsewhere."""

    scheme: str
    host: str
    ip: str
    port: int
    overridden: bool = False

    @property
    def url(self) -> str:
        """The base address with the checked ``ip`` in place of the name."""
        host = f"[{self.ip}]" if ":" in self.ip else self.ip
        return f"{self.scheme}://{host}:{self.port}"


def _normal_host(text: str) -> str:
    """The one spelling of a host. ``ValueError`` for anything unusual, such as ``127.1``."""
    if ":" in text:
        return str(IPv6Address(text))
    last = text.rpartition(".")[2]
    if text.isascii() and (last.isdigit() or last.startswith("0x")):
        return str(IPv4Address(text))  # accepts four plain decimal numbers and nothing else
    if len(text) > 253 or not _NAME.fullmatch(text):
        raise ValueError(f"{text!r} is not a plain host name")
    return text


def _split(address: str) -> tuple[str, str, int]:
    # Lower case comes after the ASCII check: some other letters turn into ASCII ones.
    match = _ADDRESS.fullmatch(address.lower()) if address.isascii() else None
    if match is None:
        # Not shown in full, because it may contain a password.
        raise TargetRefused("the address is not just scheme://host:port")
    scheme, literal, name, digits = match.groups()
    try:
        host = _normal_host(literal or name)
    except ValueError as error:
        raise TargetRefused(f"the address has an unusual host: {error}") from error
    port = int(digits) if digits else _PORTS.get(scheme, 0)
    if not 0 < port < 65_536:
        raise TargetRefused(f"the address of {host} needs a valid port")
    return scheme, host, port


def _look_up(host: str, port: int) -> list[str]:
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(entry[4][0]) for entry in found]


def _addresses(host: str, port: int, resolve: Callable[[str, int], Iterable[str]]) -> list[_Ip]:
    """Every address of the host, each once. An IPv4 address inside an IPv6 one is taken out."""
    literal = ":" in host or host.rpartition(".")[2].isdigit()
    try:
        found = [ip_address(ip) for ip in ([host] if literal else resolve(host, port))]
    except (OSError, ValueError) as error:  # an undecodable name is a ValueError too
        raise TargetRefused(f"{host} cannot be looked up: {error}") from error
    plain = [getattr(address, "ipv4_mapped", None) or address for address in found]
    if not plain or any(address.is_unspecified or address.is_multicast for address in plain):
        raise TargetRefused(f"{host} does not lead to one machine")
    return list(dict.fromkeys(plain))


def _ask_http(ip: str, port: int, path: str, timeout: float) -> str:
    """One plain request: no proxy, no redirect, and a limit for the size and for the whole time."""
    deadline = time.monotonic() + timeout
    host = f"[{ip}]" if ":" in ip else ip
    request = f"GET {path} HTTP/1.0\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n"
    received = b""
    with socket.create_connection((ip, port), timeout) as connection:
        connection.sendall(request.encode("ascii"))
        while len(received) <= _MOST_BYTES:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("the answer took too long")
            connection.settimeout(left)
            part = connection.recv(4096)
            if not part:
                break
            received += part
    head, _, body = received.partition(b"\r\n\r\n")
    status = head.partition(b"\r\n")[0].split()
    if len(status) < 2 or not status[0].startswith(b"HTTP/") or status[1] != b"200":
        said = b" ".join(status[:2])[:40].decode("ascii", "replace")
        raise TargetRefused(f"{ip}:{port} did not answer {path} with 200 but with {said!r}")
    if len(received) > _MOST_BYTES:
        raise TargetRefused(f"{ip}:{port} answered {path} with more than a marker")
    return body.decode("utf-8", "replace")


def require_disposable(
    address: str,
    *,
    marker: str,
    path: str = "/.disposable",
    timeout: float = 2.0,
    allow_host: str | None = None,
    ask: Callable[[str, int], str] | None = None,
    resolve: Callable[[str, int], Iterable[str]] = _look_up,
) -> DisposableTarget:
    """Return the target, or raise ``TargetRefused``. Call this before anything harmful.

    ``address`` is ``scheme://host:port`` and nothing more. ``marker`` is the text the target must
    return for ``GET path``; white space around the answer is ignored. ``allow_host`` names the one
    host, in lower case, that may be used without a loopback address and without a marker.

    ``ask(ip, port)`` replaces the HTTP request, for targets that speak something else. It returns
    the marker and raises ``OSError`` when nobody answers; its other exceptions pass through.
    ``ValueError`` means that an argument other than ``address`` is unusable.

    Blocks for up to ``timeout`` seconds for each address of the host. Safe to call from any
    thread; in async code use ``asyncio.to_thread``.
    """
    if len(marker) < 8 or marker != marker.strip() or marker in path:
        raise ValueError("marker needs 8 characters or more, and must not be part of path")
    if not _PATH.fullmatch(path) or timeout <= 0:
        raise ValueError("path must be a plain absolute path, and timeout positive")
    allowed = None if allow_host is None else _normal_host(allow_host)
    scheme, host, port = _split(address)
    found = _addresses(host, port, resolve)
    if host == allowed:
        return DisposableTarget(scheme, host, str(found[0]), port, overridden=True)
    for address_found in found:
        if not address_found.is_loopback:
            raise TargetRefused(f"{host} leads to {address_found}, which is no loopback address")
    if ask is None and scheme != "http":
        raise TargetRefused(f"{scheme} targets need an ask function")
    silent: OSError | None = None
    for ip in map(str, found):
        try:
            answer = _ask_http(ip, port, path, timeout) if ask is None else ask(ip, port)
        except TargetRefused:
            raise
        except OSError as error:  # nobody listens on this address of the host; try the next
            silent = error
            continue
        if answer.strip() != marker:
            raise TargetRefused(f"{ip}:{port} does not return the marker of a disposable target")
        return DisposableTarget(scheme, host, ip, port)
    raise TargetRefused(f"{host}:{port} does not answer: {silent}") from silent
