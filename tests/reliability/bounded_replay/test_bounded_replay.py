import os
import subprocess
import sys
from pathlib import Path

import pytest

from velopt.reliability.bounded_replay import FileCheckpoint, ReplayError, replay
from velopt.reliability.bounded_replay.baseline import replay_all
from velopt.reliability.bounded_replay.benchmark import MemoryCheckpoint


class Crash(BaseException):
    """Like a killed process: nobody gets to handle it."""


def log_of(count, step=1):
    """Entries at positions step, 2 * step, ... with a ``read`` as a database would do it."""
    entries = [(number * step, f"e{number}") for number in range(1, count + 1)]
    asked = []

    def read(after, limit):
        asked.append((after, limit))
        return [entry for entry in entries if entry[0] > after][:limit]

    return [entry for _, entry in entries], read, asked


@pytest.mark.parametrize("step", [1, 7])
@pytest.mark.parametrize(("count", "size"), [(0, 5), (1, 5), (5, 5), (6, 5), (23, 5), (3, 1)])
def test_everything_once_and_in_order(count, size, step):
    entries, read, asked = log_of(count, step)
    applied, checkpoint = [], MemoryCheckpoint()
    report = replay(read, applied.extend, checkpoint, block_size=size)
    assert applied == entries
    assert report.applied == count and report.position == count * step == checkpoint.load()
    assert report.blocks == checkpoint.saves == -(-count // size)
    assert report.largest_block == min(count, size)
    assert {limit for _, limit in asked} == {size}
    again = replay(read, applied.extend, checkpoint, block_size=size)
    assert again.applied == 0 and applied == entries


@pytest.mark.parametrize("moment", ["before apply", "within apply", "after apply", "after save"])
@pytest.mark.parametrize("block", [0, 2, 4])
def test_a_crash_at_any_moment_loses_nothing_and_repeats_at_most_one_block(moment, block, tmp_path):
    entries, read, _ = log_of(23)
    checkpoint, applied, calls = FileCheckpoint(tmp_path / "position"), [], 0

    def apply(part):
        nonlocal calls
        here = calls == block
        calls += 1
        if here and moment == "before apply":
            raise Crash
        if here and moment == "within apply":
            applied.extend(part[: len(part) // 2])
            raise Crash
        applied.extend(part)
        if here and moment == "after apply":
            raise Crash
        if here and moment == "after save":
            checkpoint.save(int(part[-1][1:]))
            raise Crash

    with pytest.raises(Crash):
        replay(read, apply, checkpoint, block_size=5)
    replay(read, apply, checkpoint, block_size=5)
    assert set(applied) == set(entries)
    repeated = len(applied) - len(entries)
    assert 0 <= repeated <= 5
    if moment in ("before apply", "after save"):
        assert repeated == 0
    assert sorted(os.listdir(tmp_path)) == ["position"]


CHILD = """
import os, sys
from pathlib import Path
from velopt.reliability.bounded_replay import FileCheckpoint, replay
folder, die_after = Path(sys.argv[1]), int(sys.argv[2])
done = 0
with open(folder / "applied", "a") as out:
    def apply(part):
        global done
        for entry in part:
            print(entry, file=out, flush=True)
            done += 1
            if done == die_after:
                os._exit(9)
    replay(lambda after, limit: [(n, n) for n in range(after + 1, 101)][:limit], apply,
           FileCheckpoint(folder / "position"), block_size=10)
"""


@pytest.mark.slow
def test_a_killed_process_goes_on_at_its_last_block(tmp_path):
    source = str(Path(__file__).parents[3] / "src")
    codes = [
        subprocess.run(
            [sys.executable, "-c", CHILD, str(tmp_path), str(die_after)],
            env={**os.environ, "PYTHONPATH": source},
            timeout=30,
            check=False,
        ).returncode
        for die_after in (37, 25, -1)
    ]
    assert codes == [9, 9, 0]
    applied = [int(line) for line in (tmp_path / "applied").read_text().split()]
    assert sorted(set(applied)) == list(range(1, 101))
    assert len(applied) == 100 + 7 + 5  # what the two killed runs had begun
    assert FileCheckpoint(tmp_path / "position").load() == 100


def test_an_error_leaves_the_checkpoint_before_the_block():
    _, read, _ = log_of(10)
    checkpoint = MemoryCheckpoint()

    def apply(part):
        if "e7" in part:
            raise ValueError("bad entry")

    with pytest.raises(ValueError, match="bad entry"):
        replay(read, apply, checkpoint, block_size=3)
    assert checkpoint.position == 6


@pytest.mark.parametrize(
    "block",
    [[(1, "a"), (1, "b")], [(2, "a"), (1, "b")], [(0, "a")], [(1, "a"), (2, "b"), (3, "c")]],
)
def test_a_log_that_breaks_its_contract_is_refused_before_anything_is_applied(block):
    applied = []
    with pytest.raises(ReplayError):
        replay(lambda after, limit: block, applied.extend, MemoryCheckpoint(), block_size=2)
    assert applied == []


def test_a_read_that_ignores_the_position_does_not_loop_for_ever():
    applied = []
    with pytest.raises(ReplayError, match="does not come after"):
        replay(lambda after, limit: [(1, "a")], applied.extend, MemoryCheckpoint())
    assert applied == ["a"]


@pytest.mark.parametrize("content", [b"", b"12x", b"-4", b"\xff\xfe", b"1.5"])
def test_a_damaged_checkpoint_is_reported(tmp_path, content):
    path = tmp_path / "position"
    path.write_bytes(content)
    with pytest.raises(ReplayError, match="position"):
        FileCheckpoint(path).load()


def test_a_failed_save_leaves_the_old_position_and_no_other_file(tmp_path, monkeypatch):
    checkpoint = FileCheckpoint(tmp_path / "position")
    checkpoint.save(5)

    def full(*_):
        raise OSError("no space")

    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(OSError, match="no space"):
        checkpoint.save(6)
    assert checkpoint.load() == 5 and os.listdir(tmp_path) == ["position"]


def test_the_baseline_gives_the_same_and_holds_everything():
    entries, read, _ = log_of(30)
    first, second = [], []
    whole = replay_all(read, first.extend, MemoryCheckpoint())
    blocks = replay(read, second.extend, MemoryCheckpoint(), block_size=4)
    assert first == second == entries and whole.position == blocks.position
    assert (whole.largest_block, blocks.largest_block) == (30, 4)
    assert replay_all(log_of(0)[1], first.extend, MemoryCheckpoint()).applied == 0


def test_a_block_needs_a_size():
    with pytest.raises(ValueError):
        replay(log_of(1)[1], print, MemoryCheckpoint(), block_size=0)
