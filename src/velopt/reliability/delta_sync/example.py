"""A copy that follows its source through changes, an interruption and an expired checkpoint."""

from __future__ import annotations

from collections.abc import Iterator

from velopt.reliability.delta_sync import Change, SyncCheckpoint, sync_changes
from velopt.reliability.delta_sync.benchmark import Collection


class Interrupted(Collection):
    """Loses the connection once, after a few changes."""

    broken = False

    def changes(self, since: str) -> Iterator[Change[str]]:
        for number, change in enumerate(super().changes(since)):
            if self.broken and number == 2:
                self.broken = False
                raise ConnectionError("lost")
            yield change


def main() -> None:
    source = Interrupted(items=1000, history=50)
    copy: dict[str, str] = {}
    saved: list[SyncCheckpoint | None] = [None]

    def run(title: str) -> None:
        try:
            report = sync_changes(source, copy, saved[-1], saved.append)
        except ConnectionError as error:
            print(f"{title:<28} {error}; checkpoint stays at {saved[-1] and saved[-1].position}")
            return
        how = f"everything ({report.reason})" if report.full else "changes only"
        same = "equal" if copy == source.items else "different"
        print(f"{title:<28} {how}, {report.read} read, {report.deleted} deleted, copies {same}")

    run("first run")
    for number in range(5):
        source.put(f"item-{number}", "new text")
    source.remove("item-7")
    source.broken = True
    run("connection breaks")
    run("next run")
    run("nothing happened")
    for number in range(80):
        source.put(f"item-{number}", "newer text")
    run("history was cut")


if __name__ == "__main__":
    main()
