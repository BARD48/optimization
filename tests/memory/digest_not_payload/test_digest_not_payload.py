import datetime
import json
import random
import subprocess
import sys
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

import pytest

import velopt
from velopt.memory._held import held_bytes
from velopt.memory.digest_not_payload import SeenDigests, canonical_digest
from velopt.memory.digest_not_payload.baseline import SeenPayloads

ALL_DIFFERENT = [
    *(None, False, True, 0, 1, -1, 127, 128, -128, -129, 255, 256, 2**64, -(2**64), 2**64 + 1),
    *(0.0, -0.0, 1.0, float("inf")),
    *("", "1", "True", "None", "a", "ab", "\0", "é", "e\u0301", "\ud800"),
    *(b"", b"1", b"a", b"ab"),
    *([], (), {}, [None], [[]], [[], []], [[[]]], [1], (1,), ["1"], [1, 2], [2, 1], [12]),
    *(["ab", "c"], ["a", "bc"], ["abc"], [["a"], "b"], [["a", "b"]], [["a", 1], ["b", 2]]),
    *({"a": 1}, {"a": "1"}, {"a": None}, {1: "a"}, {"1": "a"}, {"a": 1, "b": 2}, {"a": 2, "b": 1}),
    *({"a": {"b": 1}}, {"a": {}, "b": 1}, {None: 1}, {(1, 2): 3}),
]


def test_values_that_look_alike_stay_apart():
    digests = [canonical_digest(value) for value in ALL_DIFFERENT]
    for (a, left), (b, right) in combinations(zip(ALL_DIFFERENT, digests, strict=True), 2):
        assert left != right, (a, b)


def test_equal_values_agree_whatever_the_order_of_keys():
    pick = random.Random(1)
    for value in ALL_DIFFERENT:
        assert canonical_digest(value) == canonical_digest(value)
    value = {f"k{n}": {"x": n, "y": [n, {"b": 1, "a": 2}], 5: None} for n in range(20)}
    expected = canonical_digest(value)

    def shuffled(item):
        if isinstance(item, list):
            return [shuffled(part) for part in item]
        if not isinstance(item, dict):
            return item
        keys = list(item)
        pick.shuffle(keys)
        return {key: shuffled(item[key]) for key in keys}

    for _ in range(10):
        assert canonical_digest(shuffled(value)) == expected


def random_value(pick, depth=3):
    kind = pick.randrange(8 if depth else 5)
    if kind == 5:
        return [random_value(pick, depth - 1) for _ in range(pick.randrange(3))]
    if kind > 5:
        return {pick.choice("abc"): random_value(pick, depth - 1) for _ in range(pick.randrange(3))}
    return pick.choice([(None, True), (0, 1, 2), (0.5, 1.0), ("", "a", "0"), ("ab", "1")][kind])


@pytest.mark.parametrize("seed", range(4))
def test_it_finds_the_repeats_the_full_payloads_find(seed):
    pick = random.Random(seed)
    stream = [random_value(pick) for _ in range(500)]
    digests, payloads = SeenDigests(), SeenPayloads()
    found = [digests.add(value) for value in stream]
    assert found == [payloads.add(value) for value in stream]
    assert True in found and False in found and len(digests) == len(payloads)
    assert all(value in digests for value in stream)


def test_the_digest_is_the_same_in_another_process():
    value = {"b": [1, 2.5, None, True], "a": "ışık", "c": {"z": (1,), "y": b"\0"}}
    code = (
        "from velopt.memory.digest_not_payload.optimized import canonical_digest as d\n"
        f"print(d({value!a}).hex())"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
        cwd=Path(velopt.__file__).parents[1],
        check=False,
    )
    assert done.stdout.strip() == canonical_digest(value).hex(), done.stderr


def test_the_oldest_is_forgotten_and_a_repeat_counts_as_recent():
    seen = SeenDigests(max_entries=3)
    assert [seen.add(n) for n in (1, 2, 3)] == [True] * 3
    assert not seen.add(1)
    assert seen.add(4)  # 2 is now the one not seen for longest
    assert len(seen) == 3
    assert 2 not in seen and all(n in seen for n in (1, 3, 4))
    assert seen.add(2) and 3 not in seen
    for n in range(100):
        seen.add(n)
    assert len(seen) == 3


def test_a_bound_of_one():
    seen = SeenDigests(max_entries=1)
    assert [seen.add(n) for n in (1, 1, 2, 1)] == [True, False, True, True]


class Text(str):
    pass


@pytest.mark.parametrize(
    "value",
    [{1, 2}, object(), datetime.date(2020, 1, 1), bytearray(b"a"), Text("a"), OrderedDict(a=1), 1j],
)
def test_types_without_a_canonical_form_are_refused(value):
    seen = SeenDigests()
    for payload in (value, [value], {"a": value}):
        with pytest.raises(TypeError, match=type(value).__name__):
            seen.add(payload)
    assert len(seen) == 0


@pytest.mark.parametrize("options", [{"max_entries": 0}, {"digest_size": 15}, {"digest_size": 65}])
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError):
        SeenDigests(**options)


def test_the_memory_does_not_depend_on_the_payloads():
    small, large = SeenDigests(), SeenDigests()
    for n in range(200):
        small.add({"id": n})
        large.add({"id": n, "body": "x" * 5000})
    assert abs(held_bytes(small) - held_bytes(large)) < 100
    assert held_bytes(large) < len(json.dumps("x" * 5000)) * 200 / 20


def test_every_payload_is_new_for_one_thread_only():
    seen, workers = SeenDigests(), 8
    together = threading.Barrier(workers, timeout=5)

    def work(_):
        together.wait()
        return sum(seen.add({"id": n}) for n in range(200))

    with ThreadPoolExecutor(workers) as threads:
        assert sum(threads.map(work, range(workers), timeout=20)) == 200
    assert len(seen) == 200
