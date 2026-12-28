import random

import pytest

from velopt.reliability.delta_sync import (
    Change,
    CheckpointExpired,
    SyncCheckpoint,
    sync_changes,
)
from velopt.reliability.delta_sync.baseline import sync_all
from velopt.reliability.delta_sync.benchmark import Collection


class Restless(Collection):
    """Changes while it is read, and breaks off when told to."""

    def __init__(self, *arguments, pick):
        super().__init__(*arguments)
        self.pick, self.quiet = pick, False

    def _disturbed(self, rows):
        for row in rows:
            if not self.quiet and self.pick.random() < 0.02:
                raise ConnectionError
            if not self.quiet and self.pick.random() < 0.1:
                self.change()
            yield row

    def change(self):
        item = f"item-{self.pick.randrange(60)}"
        if self.pick.random() < 0.4:
            self.remove(item)
        else:
            self.put(item, str(self.pick.random()))

    def list_all(self):
        return self._disturbed(super().list_all())

    def changes(self, since):
        return self._disturbed(super().changes(since))


@pytest.mark.parametrize("seed", range(30))
def test_the_copy_equals_the_source_after_any_history(seed):
    pick = random.Random(seed)
    source = Restless(40, pick.choice([5, 30, 1000]), pick=pick)
    copy, saved, kinds = {}, [None], set()
    for _ in range(40):
        for _ in range(pick.randrange(12)):
            source.change()
        source.quiet = pick.random() < 0.5
        before = len(saved)
        try:
            report = sync_changes(source, copy, saved[-1], saved.append)
        except ConnectionError:
            assert len(saved) == before
            continue
        assert saved[-1] == report.checkpoint and len(saved) == before + 1
        kinds.add(report.reason)
        if source.quiet:
            whole = {}
            sync_all(source, whole)
            assert copy == source.items == whole
    source.quiet = True
    sync_changes(source, copy, saved[-1], saved.append)
    assert copy == source.items
    assert "no checkpoint" in kinds and "" in kinds


def test_only_changes_are_read_and_nothing_when_nothing_changed():
    source, copy, saved = Collection(500, 100), {}, []
    first = sync_changes(source, copy, None, saved.append)
    assert (first.full, first.reason, first.read) == (True, "no checkpoint", 500)
    assert sync_changes(source, copy, saved[-1], saved.append).read == 0
    source.put("item-1", "x")
    source.remove("item-2")
    source.put("new", "y")
    source.remove("new")
    report = sync_changes(source, copy, saved[-1], saved.append)
    assert (report.full, report.read, report.deleted) == (False, 4, 2)
    assert copy == source.items


@pytest.mark.parametrize("reason", ["expired", "another source", "no checkpoint"])
def test_doubt_leads_to_a_full_listing(reason):
    source, copy, saved = Collection(20, 3), {"stale": "x"}, []
    sync_changes(source, copy, None, saved.append)
    checkpoint = saved[-1]
    for number in range(5 if reason == "expired" else 1):
        source.put(f"item-{number}", "new")
    source.remove("item-9")
    if reason == "another source":
        source.name = "restored"
    if reason == "no checkpoint":
        checkpoint = None
    report = sync_changes(source, copy, checkpoint, saved.append)
    assert report.full and report.reason == reason and copy == source.items
    assert not sync_changes(source, copy, saved[-1], saved.append).full


def test_a_position_that_expires_in_the_middle_of_the_changes():
    class Cut(Collection):
        def changes(self, since):
            yield Change("item-1", "half")
            raise CheckpointExpired

    source, copy = Cut(5, 10), {"gone": "x"}
    report = sync_changes(source, copy, SyncCheckpoint(source.name, "0"), lambda c: None)
    assert report.reason == "expired" and copy == source.items and report.read == 6


def test_a_listing_that_breaks_off_deletes_nothing():
    class Broken(Collection):
        def list_all(self):
            yield "item-0", "text 0"
            raise ConnectionError

    copy, saved = {"item-1": "text 1", "item-2": "text 2"}, []
    with pytest.raises(ConnectionError):
        sync_changes(Broken(3, 10), copy, None, saved.append)
    assert copy == {"item-0": "text 0", "item-1": "text 1", "item-2": "text 2"} and saved == []


def test_a_change_during_the_run_is_read_by_the_next_one():
    class Busy(Collection):
        def list_all(self):
            yield from list(super().list_all())
            if "late" not in self.items:
                self.put("late", "after the listing")

    source, copy, saved = Busy(3, 10), {}, []
    sync_changes(source, copy, None, saved.append)
    assert "late" not in copy
    assert sync_changes(source, copy, saved[-1], saved.append).read == 1
    assert copy == source.items


def test_a_checkpoint_that_cannot_be_saved_is_an_error_and_the_work_is_repeated():
    source, copy, saved = Collection(3, 10), {}, []
    sync_changes(source, copy, None, saved.append)
    source.put("item-0", "new")

    def full(checkpoint):
        raise OSError("no space")

    with pytest.raises(OSError):
        sync_changes(source, copy, saved[-1], full)
    assert sync_changes(source, copy, saved[-1], saved.append).read == 1 and copy == source.items


def test_empty_collections_and_values_that_are_none():
    source, copy, saved = Collection(0, 10), {}, []
    assert sync_changes(source, copy, None, saved.append).read == 0
    source.put("a", None)
    sync_changes(source, copy, saved[-1], saved.append)
    assert copy == {"a": None}
