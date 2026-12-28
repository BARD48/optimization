"""The usual way: claim whenever a claimer is free."""

from __future__ import annotations


class AlwaysOpen:
    """The next stage is somebody else's business."""

    open = True

    async def ready(self) -> None:
        return

    def changed(self) -> None:
        return
