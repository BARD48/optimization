import io
import json
from pathlib import Path

import pytest

from velopt.bench.data import records
from velopt.serialization.piecewise_dump import baseline, optimized, write_json_array

OPTIONS = [
    {},
    {"ensure_ascii": False},
    {"separators": (",", ":")},
    {"sort_keys": True, "separators": (" ; ", "=")},
]


@pytest.mark.parametrize("options", OPTIONS, ids=str)
@pytest.mark.parametrize("batch", [1, 3, 256])
def test_the_bytes_are_those_of_dumps(options, batch):
    pool = [*records(12), [], {}, "[]", None, "é", [[1], {"b": 1, "a": 2}]]
    for count in (0, 1, 2, 3, 4, 6, len(pool)):
        items = pool[-count:] if count else []
        expected = json.dumps(items, **options).encode()
        for write, more in ((write_json_array, {"batch": batch}), (baseline.write_json_array, {})):
            file = io.BytesIO()
            assert write(file, iter(items), **options, **more) == len(expected)
            assert file.getvalue() == expected


def test_a_path_gets_a_complete_file_and_nothing_else(tmp_path):
    items = records(700)
    for target in (tmp_path / "a.json", str(tmp_path / "a.json")):
        size = write_json_array(target, items)
        data = (tmp_path / "a.json").read_bytes()
        assert data == json.dumps(items).encode() and len(data) == size
    assert [entry.name for entry in tmp_path.iterdir()] == ["a.json"]


def test_items_are_read_one_batch_at_a_time():
    taken, seen = 0, []

    def items():
        nonlocal taken
        for number in range(10):
            taken += 1
            yield number

    class File:
        def write(self, data):
            seen.append((taken, data))
            return len(data)

    write_json_array(File(), items(), batch=4)
    assert seen == [(4, b"[0, 1, 2, 3"), (8, b", 4, 5, 6, 7"), (10, b", 8, 9"), (10, b"]")]


def broken_source():
    yield from range(600)
    raise KeyboardInterrupt


@pytest.mark.parametrize("existing", [None, b"the old export"])
@pytest.mark.parametrize(
    ("items", "error"),
    [(broken_source, KeyboardInterrupt), (lambda: [*range(600), object()], TypeError)],
)
def test_after_an_error_the_folder_is_as_before(tmp_path, existing, items, error):
    target = tmp_path / "out.json"
    if existing:
        target.write_bytes(existing)
    with pytest.raises(error):
        write_json_array(target, items())
    assert [entry.read_bytes() for entry in tmp_path.iterdir()] == ([existing] if existing else [])


def test_an_error_of_the_disk_or_of_the_rename(tmp_path, monkeypatch):
    def full(file, pieces):
        file.write(b"[1")
        raise OSError("no space left")

    with monkeypatch.context() as patch:
        patch.setattr(optimized, "_write", full)
        with pytest.raises(OSError, match="space"):
            write_json_array(tmp_path / "a", [1])
    folder = tmp_path / "folder"
    folder.mkdir()
    with pytest.raises(OSError):
        write_json_array(folder, [1])
    with pytest.raises(FileNotFoundError):
        write_json_array(tmp_path / "missing" / "a", [1])
    assert [entry.name for entry in tmp_path.iterdir()] == ["folder"]


def test_a_file_object_stays_open_and_keeps_what_was_written(tmp_path):
    with open(tmp_path / "f", "wb") as file:
        file.write(b"head ")
        write_json_array(file, [1, 2])
        assert not file.closed
        with pytest.raises(TypeError):
            write_json_array(file, [1, object()], batch=1)
    assert Path(tmp_path / "f").read_bytes() == b"head [1, 2][1"


def test_a_default_hook():
    file = io.BytesIO()
    write_json_array(file, [{3, 1}, {2}], default=sorted, batch=1)
    assert file.getvalue() == b"[[1, 3], [2]]"


def test_a_wrong_batch(tmp_path):
    for batch in (0, -1):
        with pytest.raises(ValueError, match="batch"):
            write_json_array(tmp_path / "a", [], batch=batch)
    assert not list(tmp_path.iterdir())
