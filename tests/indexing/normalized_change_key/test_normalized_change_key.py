import json
import random

import pytest

from velopt.indexing.normalized_change_key import ChangeKey, ContentKey
from velopt.indexing.normalized_change_key.baseline import raw_changed


def words(raw):
    return " ".join(raw.decode().split())


def test_noise_is_not_a_change_and_equal_bytes_skip_the_extractor():
    calls = []
    keys = ChangeKey(lambda raw: calls.append(raw) or words(raw), version="1")
    first = keys.check(b"a b")
    assert first.changed and first.why == "new"
    calls.clear()
    assert keys.check(b"a b", first.key) == (False, first.key, "same bytes") and calls == []
    noisy = keys.check(b"a   b\n", first.key)
    assert (noisy.changed, noisy.why, len(calls)) == (False, "same content", 1)


def test_no_real_change_is_missed():
    pick = random.Random(4)
    keys = ChangeKey(words, version="1")
    for _ in range(500):
        old = [pick.choice("abc") for _ in range(pick.randint(0, 5))]
        new = [pick.choice("abc") for _ in range(pick.randint(0, 5))]
        stored = keys.check(" ".join(old).encode()).key
        fetched = ("  ".join(new) + pick.choice(["", " ", "\n"])).encode()
        assert keys.check(fetched, stored).changed == (old != new)


def test_metadata_and_version_count():
    keys = ChangeKey(words, version="1")
    stored = keys.check(b"x", metadata={"a": 1, "acl": ["g"]}).key
    assert not keys.check(b"x", stored, metadata={"acl": ["g"], "a": 1}).changed
    assert keys.check(b"x", stored, metadata={"a": 1, "acl": []}).why == "metadata"
    assert ChangeKey(words, version="2").check(b"x", stored).why == "version"


def test_a_failing_extractor_means_changed():
    keys = ChangeKey(words, version="1")
    stored = keys.check(b"ok").key
    broken = keys.check(b"\xff", stored)
    assert broken.changed and broken.why == "extractor failed" and broken.key.content is None
    assert keys.check(b"ok ", broken.key).changed
    assert not keys.check(b"\xff", broken.key).changed  # processed with exactly these bytes


def test_the_key_survives_json():
    keys = ChangeKey(words, version="1")
    stored = keys.check(b"a").key
    again = ContentKey(*json.loads(json.dumps(stored)))
    assert not keys.check(b"a ", again).changed


def test_bad_arguments():
    with pytest.raises(ValueError):
        ChangeKey(words, version="")
    with pytest.raises(ValueError):
        ChangeKey(words, version="1").check(b"", metadata={"a": float("nan")})


def test_the_baseline_calls_noise_a_change():
    _, stored = raw_changed(b"a b", None)
    assert raw_changed(b"a  b", stored)[0] and not raw_changed(b"a b", stored)[0]
