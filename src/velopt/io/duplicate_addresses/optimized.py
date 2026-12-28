"""Fetch one address per content: bring addresses to one form, learn which parameters are idle.

The same page hangs at many addresses: with capitals in the host, with a fragment, with the
parameters in another order, and above all with parameters that only track where a visitor came
from. The first kind follows from the standard. The last kind differs from site to site, but it
shows in the contents: if the page stays the same whatever the parameter says, on enough
different pages and without a single exception, the parameter does not matter there.
"""

from __future__ import annotations

import hashlib
import re
from collections import OrderedDict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit

#: Different combinations of parameters watched per pattern; more are not learned.
_MOST_SETS = 256
_PORTS = {"http": ":80", "https": ":443"}

Pairs = tuple[tuple[str, str], ...]
Key = tuple[str, Pairs]


def _parts(url: str) -> tuple[str, str, Pairs]:
    """Everything before the query, its pattern, and the sorted parameters."""
    split = urlsplit(url)
    user, at, host = split.netloc.rpartition("@")
    host = host.lower().removesuffix(_PORTS.get(split.scheme, ":"))
    front = f"{split.scheme}://{user}{at}{host}"
    path = split.path or "/"
    pairs = parse_qsl(split.query, keep_blank_values=True, errors="surrogateescape")
    ordered = tuple(sorted(pairs, key=lambda pair: pair[0]))  # equal names keep their order
    return front + path, front + re.sub(r"[^/]*\d[^/]*", "*", path), ordered


def canonical(url: str) -> str:
    """One form for addresses that are equal by the standard, with the parameters sorted."""
    place, _, pairs = _parts(url)
    query = urlencode(pairs, errors="surrogateescape")
    return f"{place}?{query}" if query else place


@dataclass(frozen=True)
class Learned:
    """``first`` is the earliest address with this content; the address itself if it is new.

    ``doubtful`` lists addresses that :meth:`PatternWatch.known` had answered from a rule that
    has just turned out wrong. Fetch them.
    """

    first: str
    doubtful: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Record:
    digest: bytes
    url: str
    form: str


class _Pattern:
    """What is known about the addresses of one shape, such as ``http://host/item/*``."""

    def __init__(self, needed: int, most: int) -> None:
        self.needed = needed
        self.idle: frozenset[str] = frozenset()
        self.records: OrderedDict[Key, _Record] = OrderedDict()
        self.twins: dict[tuple[str, bytes], Pairs] = {}
        self.agreed: dict[frozenset[str], set[bytes]] = {}
        self.rejected: set[frozenset[str]] = set()
        self.skipped: deque[str] = deque(maxlen=most)
        self.answers = 0

    def key(self, place: str, pairs: Pairs) -> Key:
        return place, tuple(pair for pair in pairs if pair[0] not in self.idle)

    def forget(self, key: Key) -> None:
        record = self.records.pop(key, None)
        if record and self.twins.get((key[0], record.digest)) == key[1]:
            del self.twins[key[0], record.digest]

    def add(self, key: Key, record: _Record) -> None:
        self.forget(key)
        self.records[key] = record
        twin = self.twins.setdefault((key[0], record.digest), key[1])
        differing = frozenset(name for name, _ in set(twin) ^ set(key[1]))
        if not differing or differing in self.rejected:
            return
        if differing not in self.agreed and len(self.agreed) + len(self.rejected) >= _MOST_SETS:
            return
        contents = self.agreed.setdefault(differing, set())
        contents.add(record.digest)
        if len(contents) >= self.needed:
            self._decide(differing)

    def _decide(self, names: frozenset[str]) -> None:
        """Leave ``names`` out, unless any two addresses that then coincide differ in content."""
        del self.agreed[names]
        before, idle = self.idle, self.idle | names
        self.idle = idle
        merged: OrderedDict[Key, _Record] = OrderedDict()
        for (place, pairs), record in self.records.items():
            if merged.setdefault(self.key(place, pairs), record).digest != record.digest:
                self.idle = before
                self.rejected.add(names)
                return
        self.records = merged
        self.twins = {(key[0], record.digest): key[1] for key, record in merged.items()}
        self.agreed.clear()


class PatternWatch:
    """Tells which addresses need no fetch because their content is already there.

    A parameter, or several that change together, is left out for addresses of one shape after
    ``sample`` different contents each came unchanged with different values of it, and if none of
    the addresses seen speaks against it. Every ``recheck_every``-th answer that rests on such a
    rule is ``None`` instead, so that the address is fetched and the rule tested. If it fails, all
    that was learned for the shape is dropped and twice the sample is asked for.

    At most ``max_patterns`` shapes with ``max_records`` addresses each are remembered; what falls
    out is fetched again. No network and no clock. One thread or event loop at a time.
    """

    def __init__(
        self,
        *,
        sample: int = 5,
        recheck_every: int = 20,
        max_patterns: int = 1_000,
        max_records: int = 10_000,
    ) -> None:
        if min(sample, max_patterns, max_records) < 1 or recheck_every < 2:
            raise ValueError("the limits must be at least 1, and recheck_every at least 2")
        self._sample, self._every = sample, recheck_every
        self._most_patterns, self._most_records = max_patterns, max_records
        self._patterns: OrderedDict[str, _Pattern] = OrderedDict()
        self._first: OrderedDict[bytes, str] = OrderedDict()

    def idle_parameters(self, url: str) -> frozenset[str]:
        """The parameters currently left out for addresses like ``url``."""
        pattern = self._patterns.get(_parts(url)[1])
        return pattern.idle if pattern else frozenset()

    def known(self, url: str) -> str | None:
        """The address, as given to :meth:`learn`, whose content stands for ``url``, or ``None``."""
        place, shape, pairs = _parts(url)
        pattern = self._patterns.get(shape)
        record = pattern.records.get(pattern.key(place, pairs)) if pattern else None
        if pattern is None or record is None:
            return None
        self._patterns.move_to_end(shape)
        if record.form != canonical(url):
            pattern.answers += 1
            if pattern.answers % self._every == 0:
                return None
            pattern.skipped.append(url)
        return record.url

    def learn(self, url: str, content: bytes) -> Learned:
        """Note what ``url`` contained. Remove from ``content`` what differs at every fetch."""
        place, shape, pairs = _parts(url)
        digest = hashlib.blake2b(content, digest_size=16).digest()
        pattern = self._patterns.get(shape) or _Pattern(self._sample, self._most_records)
        record = _Record(digest, url, canonical(url))
        doubtful: tuple[str, ...] = ()
        before = pattern.records.get(pattern.key(place, pairs))
        if before and before.digest != digest:
            if self._first.get(before.digest) == before.url:
                del self._first[before.digest]
            if before.form != record.form:
                doubtful = tuple(pattern.skipped)
                pattern = _Pattern(pattern.needed * 2, self._most_records)
        pattern.add(pattern.key(place, pairs), record)
        if len(pattern.records) > self._most_records:
            pattern.forget(next(iter(pattern.records)))
        self._patterns[shape] = pattern
        self._patterns.move_to_end(shape)
        if len(self._patterns) > self._most_patterns:
            self._patterns.popitem(last=False)
        first = self._first.setdefault(digest, url)
        if len(self._first) > self._most_records:
            self._first.popitem(last=False)
        return Learned(first, doubtful)


def fetch_distinct(
    urls: Iterable[str], fetch: Callable[[str], bytes], watch: PatternWatch
) -> dict[str, bytes]:
    """The content for every address, fetching only those that ``watch`` does not know."""
    contents: dict[str, bytes] = {}
    waiting = deque(urls)
    while waiting:
        url = waiting.popleft()
        if url in contents:
            continue
        same = watch.known(url)
        if same is not None and same in contents:
            contents[url] = contents[same]
            continue
        content = fetch(url)
        learned = watch.learn(url, content)
        first = contents.get(learned.first)
        contents[url] = first if first == content else content  # held once
        for doubtful in learned.doubtful:
            contents.pop(doubtful, None)
            waiting.append(doubtful)
    return contents
