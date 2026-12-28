import gc
import re
import threading
import weakref

import pytest

from velopt.caching.compiled_cache import CompiledCache
from velopt.caching.compiled_cache.benchmark import compile_schema


class Compiler:
    def __init__(self):
        self.calls = []

    def __call__(self, source, **options):
        self.calls.append((source, options))
        if source == "invalid":
            raise ValueError("position 3")
        if source == "unlucky":
            raise ConnectionError("try again")
        return object()


def test_equal_content_in_new_objects_is_compiled_once():
    compiler = Compiler()
    cache = CompiledCache(compiler)
    first = cache.get({"type": "object", "list": [1, {"a": None}]})
    assert cache.get({"type": "object", "list": [1, {"a": None}]}) is first
    assert len(compiler.calls) == 1
    assert cache.stats() == {"entries": 1, "hits": 1, "misses": 1}


def test_equal_sources_share_an_entry_however_their_parts_are_shared():
    cache = CompiledCache(Compiler())
    part = "".join(["a", "b"])
    shared, separate = [part, part, "ab"], ["".join(["a", "b"]) for _ in range(3)]
    assert cache.get(shared) is cache.get(separate) is cache.get(["ab"] * 3)


def test_a_source_that_is_changed_afterwards_is_another_one():
    cache = CompiledCache(Compiler())
    source = {"items": [1]}
    first = cache.get(source)
    source["items"].append(2)
    assert cache.get(source) is not first
    assert cache.get({"items": [1]}) is first


def test_sources_that_look_alike_are_kept_apart():
    compiler = Compiler()
    cache = CompiledCache(compiler)
    sources = [
        "1",
        b"1",
        1,
        1.0,
        True,
        None,
        "None",
        "",
        [],
        {},
        [[]],
        ["ab"],
        ["a", "b"],
        ["a", ["b"]],
        [["a"], "b"],
        {"a": "b"},
        {"a": {"b": 1}},
        {"a": {"b": "1"}},
        {1: "a"},
        {"1": "a"},
        "s1:a",
        ["s1:a"],
        "\ud800",
        -1,
        2**80,
    ]
    results = [cache.get(source) for source in sources]
    assert len(set(map(id, results))) == len(sources) == len(compiler.calls)
    assert [cache.get(source) for source in sources] == results


def test_options_are_part_of_the_key():
    cache = CompiledCache(re.compile)
    plain, folded = cache.get("a"), cache.get("a", flags=re.IGNORECASE)
    assert not plain.match("A") and folded.match("A")
    assert cache.get("a", flags=re.IGNORECASE) is folded
    compiler = Compiler()
    cache = CompiledCache(compiler)
    options = [{}, {"x": 1}, {"x": True}, {"x": "1"}, {"y": 1}, {"x": 1, "y": 1}, {"x": None}]
    assert len({id(cache.get("a", **chosen)) for chosen in options}) == len(options)
    assert cache.get("a", y=1, x=1) is cache.get("a", x=1, y=1)


def test_an_invalid_source_is_compiled_once_and_reported_each_time():
    compiler = Compiler()
    cache = CompiledCache(compiler)
    caught = []
    for _ in range(3):
        with pytest.raises(ValueError, match="position 3") as info:
            cache.get("invalid")
        caught.append(info.value)
    assert len(compiler.calls) == 1
    assert len(set(map(id, caught))) == 3  # no shared object, so no shared traceback


def test_a_remembered_error_has_all_its_attributes():
    cache = CompiledCache(re.compile)
    with pytest.raises(re.error) as usual:
        re.compile("ab(")
    for _ in range(2):
        with pytest.raises(re.error) as again:
            cache.get("ab(")
        for name in ("msg", "pattern", "pos", "lineno", "colno", "args"):
            assert getattr(again.value, name) == getattr(usual.value, name)


def test_an_error_that_cannot_be_copied_is_still_the_same_error():
    class Difficult(ValueError):
        def __init__(self, where, *, why):
            super().__init__(f"{where}: {why}")

    def compile(source):
        raise Difficult("line 1", why="no")

    cache = CompiledCache(compile)
    for _ in range(3):
        with pytest.raises(Difficult, match="line 1: no"):
            cache.get("x")
    assert cache.stats()["misses"] == 1


def test_a_remembered_error_keeps_no_caller_alive():
    class Big:
        pass

    cache = CompiledCache(Compiler())

    def caller():
        big = Big()
        with pytest.raises(ValueError, match="position"):
            cache.get("invalid")
        return weakref.ref(big)

    alive = caller()
    gc.collect()
    assert alive() is None
    ((_, stored),) = cache._entries.values()
    assert stored.__traceback__ is None and stored.__context__ is None


def test_an_error_that_does_not_mean_invalid_is_not_remembered():
    compiler = Compiler()
    cache = CompiledCache(compiler)
    for _ in range(2):
        with pytest.raises(ConnectionError):
            cache.get("unlucky")
    assert len(compiler.calls) == 2 and cache.stats()["entries"] == 0
    cache = CompiledCache(compiler, errors=(ConnectionError,))
    for _ in range(2):
        with pytest.raises(ConnectionError):
            cache.get("unlucky")
    assert len(compiler.calls) == 3


def test_the_number_of_entries_is_bounded_for_both_kinds():
    compiler = Compiler()
    cache = CompiledCache(compiler, max_entries=2)
    first = cache.get("a")
    with pytest.raises(ValueError):
        cache.get("invalid")
    assert cache.get("a") is first
    cache.get("b")
    assert cache.stats()["entries"] == 2
    assert cache.get("a") is first
    with pytest.raises(ValueError):
        cache.get("invalid")
    assert [source for source, _ in compiler.calls] == ["a", "invalid", "b", "invalid"]
    with pytest.raises(ValueError, match="max_entries"):
        CompiledCache(compiler, max_entries=0)


def test_what_cannot_be_described_is_refused():
    cache = CompiledCache(Compiler())
    endless = []
    endless.append(endless)
    for source in (object(), {"a": object()}, endless):
        with pytest.raises(TypeError, match="plain values"):
            cache.get(source)
    with pytest.raises(TypeError, match="unhashable"):
        cache.get("a", option=[])


def test_none_is_a_valid_result():
    calls = []
    cache = CompiledCache(calls.append)
    assert cache.get("a") is None and cache.get("a") is None and calls == ["a"]


def test_threads_get_the_object_of_their_source():
    cache = CompiledCache(re.compile, max_entries=3)
    start, wrong = threading.Barrier(5), []

    def work(seed):
        start.wait(5)
        for step in range(500):
            number = (seed + step) % 6
            if cache.get(f"x{number}").pattern != f"x{number}":
                wrong.append(number)

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == [] and cache.stats()["entries"] == 3


SCHEMA = {
    "type": "object",
    "required": ["name"],
    "properties": {
        "name": {"type": "string", "pattern": "^A"},
        "tags": {"type": "array", "items": {"type": "integer", "minimum": 1}},
        "kind": {"enum": ["x"], "type": "string"},
    },
}


@pytest.mark.parametrize(
    ("value", "problems"),
    [
        ({"name": "Ada", "tags": [1, 2]}, []),
        ({}, ["$: no name"]),
        ([], ["$: not of type object"]),
        ({"name": "Bob"}, ["$.name: does not match"]),
        (
            {"name": "Ada", "tags": [0, True]},
            ["$.tags[]: below 1", "$.tags[]: not of type integer"],
        ),
        ({"name": "Ada", "kind": "y"}, ["$.kind: not one of ['x']"]),
    ],
)
def test_the_demonstration_compiler(value, problems):
    assert compile_schema(SCHEMA)(value) == problems


def test_names_in_a_schema_do_not_get_into_the_source():
    name = "x'] or print('run')\n#"
    check = compile_schema({"required": [name], "properties": {name: {"type": "integer"}}})
    assert check({name: 1}) == [] and check({}) == [f"$: no {name}"]


def test_the_demonstration_compiler_finds_mistakes():
    assert compile_schema(SCHEMA, closed=True)({"name": "Ada", "x": 1}) == ["$: unexpected x"]
    with pytest.raises(ValueError, match=r"\$\.a: unknown type 'text'"):
        compile_schema({"properties": {"a": {"type": "text"}}})
