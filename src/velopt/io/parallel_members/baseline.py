"""The usual way: the library compresses one member after the other while it writes them."""

from __future__ import annotations

import os
import zipfile
from collections.abc import Iterable
from pathlib import Path

from velopt.io.parallel_members.optimized import Source


def write_archive(
    target: str | os.PathLike[str], members: Iterable[tuple[str, Source]], *, level: int = 6
) -> None:
    """Write the archive with ``zipfile``. It replaces an older target only when complete."""
    target = Path(target)
    work = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    try:
        with zipfile.ZipFile(work, "x", zipfile.ZIP_DEFLATED, compresslevel=level) as archive:
            for name, source in members:
                if isinstance(source, bytes):
                    info = zipfile.ZipInfo(name)
                    info.external_attr = 0o600 << 16
                    archive.writestr(info, source, zipfile.ZIP_DEFLATED, level)
                else:
                    archive.write(source, name)
        os.replace(work, target)
    finally:
        work.unlink(missing_ok=True)
