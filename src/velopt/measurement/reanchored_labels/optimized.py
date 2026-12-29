"""Find labelled items again by their content, and say which ones could not be found.

A test set that names identifiers is worthless after the data was imported again: every variant
scores zero, and they all look alike. A label that also keeps the digest of the item it meant and
the passage that made it relevant can be found again: by the digest if the item is unchanged,
otherwise by windows of words from the passage that must stand literally in the new item.

Nothing is guessed from similarity. A label that cannot be resolved stays in the list, is never
counted as passed, and too many of them leave a comparison undecided.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256

#: Words in one entry of the index; no window is shorter.
_GRAM = 3


@dataclass(frozen=True)
class Label:
    """One expected item of one test case, as it was when the label was made.

    ``old_id`` is kept, never changed. ``passage`` is the labelled text. ``digest`` is
    :func:`content_digest` of the whole item then, or ``None``.
    """

    case: str
    old_id: str
    passage: str
    digest: str | None = None


@dataclass(frozen=True)
class Anchor:
    """Where a label is now.

    ``how`` is ``"digest"``, ``"passage"``, ``"ambiguous"`` or ``"unresolved"``. ``ids`` are in
    sorted order; those of an ambiguous label are the candidates, for a person to look at.
    ``share`` is the share of the passage's windows that the ``ids`` hold together (1.0 for a
    digest); for an unresolved label, the best that any single item holds.
    """

    label: Label
    ids: tuple[str, ...]
    how: str
    share: float
    reason: str = ""

    @property
    def resolved(self) -> bool:
        return self.how in ("digest", "passage")


@dataclass(frozen=True)
class LabelScore:
    """Labels, as (case, old_id), by what became of them."""

    hit: frozenset[tuple[str, str]]
    missed: frozenset[tuple[str, str]]
    unresolved: frozenset[tuple[str, str]]

    @property
    def total(self) -> int:
        return len(self.hit) + len(self.missed) + len(self.unresolved)

    @property
    def recall(self) -> float:
        """Hits among *all* labels: an unresolved one is not passed."""
        return len(self.hit) / self.total if self.total else 0.0

    @property
    def unresolved_share(self) -> float:
        return len(self.unresolved) / self.total if self.total else 0.0


@dataclass(frozen=True)
class ScoreComparison:
    """``verdict`` is ``"better"``, ``"worse"``, ``"same"`` or ``"undecided"``.

    ``difference`` is candidate minus reference, as a share of the labels resolved for both.
    """

    verdict: str
    difference: float
    reason: str


def content_digest(text: str) -> str:
    """A digest of the text that ignores how its white space is written."""
    return sha256(" ".join(text.split()).encode("utf-8", "surrogatepass")).hexdigest()


def _windows(words: Sequence[str], count: int, size: int) -> list[tuple[str, ...]]:
    """``count`` runs of ``size`` words, spread from the first to the last possible start."""
    size = min(size, len(words))
    room = len(words) - size
    starts = {i * room // (count - 1) for i in range(count)} if count > 1 else {room // 2}
    return [tuple(words[start : start + size]) for start in sorted(starts)]


def reanchor(
    labels: Sequence[Label],
    items: Mapping[str, str],
    *,
    windows: int = 5,
    words: int = 8,
    least_share: float = 0.4,
    min_words: int = 4,
    several: str = "all",
) -> list[Anchor]:
    """One :class:`Anchor` for every label, in the order of the labels.

    ``items`` maps the present identifiers to their texts. A label whose digest is that of an item
    gets that item. Otherwise ``windows`` runs of ``words`` words are taken from its passage, and
    every item that holds at least ``least_share`` of them literally, as whole words with any
    white space between, is accepted. So a passage that was cut in two is found in both parts, as
    far as each part holds that share. Case and punctuation count.

    With ``several="all"`` every accepted item is named. With ``"ambiguous"`` a label is marked
    ambiguous if one of its items adds nothing to another: the same digest twice, or one item's
    windows all held by a second one. Items that each hold something of their own, as the parts of
    a cut passage do, are not ambiguous.

    A passage of fewer than ``min_words`` words is not searched for. The result does not depend on
    the order of ``items``. Raises ``ValueError`` for numbers that make no sense.
    """
    if windows < 1 or words < _GRAM or min_words < _GRAM or not 0 < least_share <= 1:
        raise ValueError(f"windows >= 1, words and min_words >= {_GRAM}, 0 < least_share <= 1")
    if several not in ("all", "ambiguous"):
        raise ValueError("several must be 'all' or 'ambiguous'")

    by_digest: dict[str, list[str]] = {}
    if any(label.digest for label in labels):
        for identifier in sorted(items):
            by_digest.setdefault(content_digest(items[identifier]), []).append(identifier)

    # Only the word runs that some window holds are indexed.
    searched: dict[int, list[tuple[str, ...]]] = {}
    wanted: dict[tuple[str, ...], set[str]] = {}
    for number, label in enumerate(labels):
        if label.digest in by_digest:
            continue
        passage = label.passage.split()
        if len(passage) < min_words:
            continue
        searched[number] = _windows(passage, windows, words)
        for window in searched[number]:
            for at in range(len(window) - _GRAM + 1):
                wanted[window[at : at + _GRAM]] = set()
    texts: dict[str, str] = {}
    if wanted:
        for identifier, text in items.items():
            found = text.split()
            texts[identifier] = f" {' '.join(found)} "
            for gram in zip(*(found[i:] for i in range(_GRAM)), strict=False):
                holders = wanted.get(gram)
                if holders is not None:
                    holders.add(identifier)

    anchors = []
    for number, label in enumerate(labels):
        if label.digest in by_digest:
            ids = tuple(by_digest[label.digest])
            how = "ambiguous" if several == "ambiguous" and len(ids) > 1 else "digest"
            reason = "several items have this content" if how == "ambiguous" else ""
            anchors.append(Anchor(label, ids, how, 1.0, reason))
        elif number not in searched:
            anchors.append(Anchor(label, (), "unresolved", 0.0, "the passage is too short"))
        else:
            anchors.append(
                _by_passage(label, searched[number], wanted, texts, least_share, several)
            )
    return anchors


def _by_passage(
    label: Label,
    windows: list[tuple[str, ...]],
    index: Mapping[tuple[str, ...], set[str]],
    texts: Mapping[str, str],
    least_share: float,
    several: str,
) -> Anchor:
    held: dict[str, set[int]] = {}
    for number, window in enumerate(windows):
        rarest = min(
            (index[window[at : at + _GRAM]] for at in range(len(window) - _GRAM + 1)), key=len
        )
        literal = f" {' '.join(window)} "
        for identifier in rarest:
            if literal in texts[identifier]:
                held.setdefault(identifier, set()).add(number)
    total = len(windows)
    ids = tuple(sorted(i for i, found in held.items() if len(found) / total >= least_share - 1e-9))
    if not ids:
        best = max((len(found) for found in held.values()), default=0) / total
        return Anchor(label, (), "unresolved", best, "no item holds enough of the passage")
    share = len(set().union(*(held[i] for i in ids))) / total
    if several == "ambiguous" and any(
        held[one] <= held[other] for one in ids for other in ids if one != other
    ):
        return Anchor(label, ids, "ambiguous", share, "several items hold the same of it")
    return Anchor(label, ids, "passage", share)


def score_answers(anchors: Sequence[Anchor], answers: Mapping[str, Collection[str]]) -> LabelScore:
    """A resolved label is hit if the answers of its case hold one of its items.

    For a passage that was cut in two, one part is enough. Raises ``ValueError`` if two anchors
    have the same case and old identifier.
    """
    hit: set[tuple[str, str]] = set()
    missed: set[tuple[str, str]] = set()
    unresolved: set[tuple[str, str]] = set()
    for anchor in anchors:
        key = (anchor.label.case, anchor.label.old_id)
        if key in hit or key in missed or key in unresolved:
            raise ValueError(f"the label {key} is there twice")
        if not anchor.resolved:
            unresolved.add(key)
        elif any(i in answers.get(anchor.label.case, ()) for i in anchor.ids):
            hit.add(key)
        else:
            missed.add(key)
    return LabelScore(frozenset(hit), frozenset(missed), frozenset(unresolved))


def compare_scores(
    reference: LabelScore,
    candidate: LabelScore,
    *,
    most_unresolved: float = 0.1,
    margin: float = 0.0,
) -> ScoreComparison:
    """Compare two variants on the labels that are resolved for both.

    Undecided if more than ``most_unresolved`` of the labels of either are unresolved, or if none
    is resolved for both. A difference within ``margin`` is ``"same"``. This is arithmetic, not a
    test of significance. Raises ``ValueError`` if the two do not score the same labels.
    """
    if not 0 <= most_unresolved <= 1 or margin < 0:
        raise ValueError("most_unresolved from 0 to 1 and margin >= 0 are needed")
    one = reference.hit | reference.missed | reference.unresolved
    if one != candidate.hit | candidate.missed | candidate.unresolved:
        raise ValueError("the two scores are not of the same labels")
    both = one - reference.unresolved - candidate.unresolved
    difference = (
        (len(candidate.hit & both) - len(reference.hit & both)) / len(both) if both else 0.0
    )
    worst = max(reference.unresolved_share, candidate.unresolved_share)
    if worst > most_unresolved:
        return ScoreComparison("undecided", difference, f"{worst:.0%} of the labels unresolved")
    if not both:
        return ScoreComparison("undecided", difference, "no label is resolved for both")
    verdict = "better" if difference > margin else "worse" if difference < -margin else "same"
    return ScoreComparison(verdict, difference, f"{len(both)} labels resolved for both")
