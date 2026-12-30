"""The usual way: read the file, encode it and build the whole body."""

from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from typing import Any

from velopt.io.streamed_member.optimized import Member


def base64_body(document: Any, data: bytes, **options: Any) -> bytes:
    text = base64.b64encode(data).decode("ascii")

    def fill(value: Any) -> Any:
        if isinstance(value, Member):
            return value.prefix + text
        raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")

    return json.dumps(document, default=fill, **options).encode()


def multipart_body(
    fields: Sequence[tuple[str, str]],
    data: bytes,
    *,
    name: str,
    filename: str,
    boundary: str,
    file_type: str = "application/octet-stream",
) -> bytes:
    """For names without quotes and line breaks."""
    start = f"--{boundary}\r\nContent-Disposition: form-data; "
    parts = [f'{start}name="{field}"\r\n\r\n{value}\r\n'.encode() for field, value in fields]
    head = f'{start}name="{name}"; filename="{filename}"\r\nContent-Type: {file_type}\r\n\r\n'
    return b"".join([*parts, head.encode(), data, f"\r\n--{boundary}--\r\n".encode()])
