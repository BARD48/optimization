import pytest

from velopt.measurement import find_shared_containers, read_sources
from velopt.measurement.cache_scope_inventory import baseline
from velopt.measurement.cache_scope_inventory.benchmark import modules


def keys(source, **options):
    return [
        c.key.removeprefix("m:") for c in find_shared_containers({"m": source}, **options).found
    ]


@pytest.mark.parametrize(
    "value",
    [
        "{}",
        "[]",
        "set()",
        "dict()",
        "defaultdict(list)",
        "collections.OrderedDict()",
        "deque(maxlen=3)",
        "{k: 1 for k in 'ab'}",
        "WeakValueDictionary()",
        "queue.Queue()",
    ],
)
def test_a_new_container_fails_by_default(value):
    inventory = find_shared_containers({"m": f"x = {value}"})
    assert [c.key for c in inventory.unlisted] == ["m:x"] and inventory.problems


def test_every_shape_is_found():
    source = """
from functools import cache, lru_cache
if True:
    under_if = {}
try:
    under_try: list = []
except ImportError:
    fallback = set()
class A:
    shared = []
    class B:
        deeper = {}
    @lru_cache(maxsize=2)
    def method(self, x): return x
    def plain(self, x=None, *, seen=set()): return x
@cache
def f(x): return x
g = lru_cache(maxsize=None)(len)
h = lru_cache(len)
var = ContextVar("var", default={})
"""
    assert keys(source) == [
        "A.B.deeper",
        "A.method",
        "A.plain(seen)",
        "A.shared",
        "f",
        "fallback",
        "g",
        "h",
        "under_if",
        "under_try",
        "var",
    ]


def test_containers_of_an_instance_created_once_are_included():
    source = """
class Store:
    kept: dict = field(default_factory=dict)
    def __init__(self):
        self.items = {}
        self.name = "x"
        if True:
            self.log: list = []
store = Store()
def make():
    local = Store()
"""
    assert keys(source) == ["store.items", "store.kept", "store.log"]
    other = {"a": "class Pool:\n    def __init__(self):\n        self.free = []", "b": "p = Pool()"}
    assert [c.key for c in find_shared_containers(other).found] == ["b:p.free"]


def test_what_is_bound_to_a_scope_or_immutable_is_not_reported():
    source = """
var = ContextVar("var")
safe = ContextVar("safe", default=None)
mine = TenantCache()
pair = (1, 2)
frozen = frozenset({1})
__all__ = ["x"]
def f(x=(), y=None): return x
"""
    assert keys(source, scoped=["TenantCache"], containers=["TenantCache"]) == []
    assert keys("mine = TenantCache()", containers=["TenantCache"]) == ["mine"]


def test_the_rule_for_constants():
    passes = "A = [1]\nB: Final = {1: 2}\nprint(A[0], B.get(1))"
    inventory = find_shared_containers({"m": passes})
    assert [c.key for c in inventory.constants] == ["m:A", "m:B"] and not inventory.problems
    for write in (
        "A.append(2)",
        "A[0] = 2",
        "del A[0]",
        "A += [1]",
        "global A",
        "import m\nm.A.clear()",
    ):
        source = f"A = [1]\ndef f():\n    {write.replace(chr(10), chr(10) + '    ')}"
        assert keys(source) == ["A"], write
    assert keys("A = []\nb = [1]") == ["A", "b"]  # empty, and not upper case
    other = {"m": "A = {1: 2}", "n": "from m import A\nA[3] = 4"}
    assert [c.key for c in find_shared_containers(other).found] == ["m:A"]


def test_reasons_are_demanded_and_stale_ones_reported():
    listed = {"m:x": "shared on purpose", "m:y": "  ", "m:gone": "once", "m:C": "constant"}
    inventory = find_shared_containers({"m": "x = {}\ny = {}\nC = [1]"}, listed)
    assert inventory.unlisted == ()
    assert inventory.stale == ("m:C", "m:gone") and inventory.without_reason == ("m:y",)
    assert len(inventory.problems) == 3


def test_a_package_folder_is_read(tmp_path):
    package = tmp_path / "pkg"
    (package / "sub").mkdir(parents=True)
    (package / "__init__.py").write_text("a = {}", encoding="utf-8")
    (package / "sub" / "mod.py").write_text("b = []  # é", encoding="utf-8")
    sources = read_sources(package)
    assert list(sources) == ["pkg", "pkg.sub.mod"]
    assert [c.key for c in find_shared_containers(sources).found] == ["pkg.sub.mod:b", "pkg:a"]


def test_a_file_that_does_not_parse_is_an_error():
    with pytest.raises(SyntaxError):
        find_shared_containers({"m": "def ("})


def test_the_search_by_name_misses_most():
    sources = modules(10)
    named = set(baseline.grep_caches(sources))
    read = {c.key for c in find_shared_containers(sources).found}
    assert named < read and len(read) == 40
