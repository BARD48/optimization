import random
import threading

import pytest

from velopt.serialization.head_with_continuation import Continuations, Excerpt, UnknownHandle
from velopt.serialization.head_with_continuation.benchmark import SUITE


def size(value):
    return len(str(value).encode("utf-8", "surrogatepass"))


def read_all(scope, excerpt, budget=lambda: 200):
    pieces, handle, at = [excerpt.text], excerpt.handle, excerpt.end
    while handle:
        room = budget()
        more = scope.read(handle, room)
        assert size(more) <= room and more.start == at < more.end and more.text
        pieces.append(more.text)
        handle, at = more.handle, more.end
    assert at == excerpt.size
    return "".join(pieces)


def random_text(pick, longest):
    return "".join(pick.choices("ab \nçığ€漢😀", k=pick.randint(0, longest)))


def test_results_that_fit_are_passed_on_as_they_are():
    with Continuations() as scope:
        texts = ["", "short", "ğü"]
        excerpts = scope.fit(texts, 9)
        assert [excerpt.text for excerpt in excerpts] == texts
        assert all(excerpt.complete and str(excerpt) == excerpt.text for excerpt in excerpts)
        assert scope.stored == 0 and scope.fit([], 0) == []


def test_only_the_largest_are_cut_and_all_to_the_same_size():
    with Continuations() as scope:
        texts = ["a" * 100, "b" * 5000, "c" * 300, "d" * 9000]
        excerpts = scope.fit(texts, 1000)
        assert excerpts[0].text == texts[0] and excerpts[2].text == texts[2]
        assert 295 <= size(excerpts[1]) == size(excerpts[3]) <= 300
        # Half of what is left is now enough for the second largest.
        excerpts = scope.fit(texts, 10_500)
        assert [excerpt.complete for excerpt in excerpts] == [True, True, True, False]


def test_a_cut_says_how_large_the_whole_is():
    with Continuations() as scope:
        (excerpt,) = scope.fit(["x" * 5000], 200)
        assert (excerpt.start, excerpt.size, excerpt.complete) == (0, 5000, False)
        assert excerpt.end == len(excerpt.text) > 100
        note = f"\n[bytes 0 to {excerpt.end} of 5000; read on with {excerpt.handle}]"
        assert str(excerpt) == excerpt.text + note
        last = scope.read(excerpt.handle, 10_000)
        assert (last.end, last.handle) == (5000, None)
        assert str(last).endswith(f"[bytes {last.start} to 5000 of 5000; end]")


def test_the_budget_holds_and_every_byte_can_be_reached():
    pick = random.Random(6)
    for _ in range(60):
        texts = [random_text(pick, pick.choice([5, 50, 3000])) for _ in range(pick.randint(1, 8))]
        budget = pick.randint(100, 400) * len(texts)
        with Continuations() as scope:
            excerpts = scope.fit(texts, budget)
            total = sum(size(text) for text in texts)
            assert sum(map(size, excerpts)) <= budget
            if total > budget:  # the room is used, up to a character and a digit per result
                assert sum(map(size, excerpts)) >= budget - 8 * len(texts)
            else:
                assert all(excerpt.complete for excerpt in excerpts)
            again = [read_all(scope, e, lambda: pick.randint(80, 900)) for e in excerpts]
            assert again == texts


def test_text_is_cut_only_between_characters():
    with Continuations() as scope:
        text = "😀漢ç." * 200
        seen = set()
        for budget in range(100, 120):
            (excerpt,) = scope.fit([text], budget)
            seen.add(excerpt.end)
            assert text.startswith(excerpt.text) and size(excerpt.text) == excerpt.end
            assert read_all(scope, excerpt, lambda: 85) == text
        assert len(seen) > 3


def test_a_half_surrogate_does_not_break_it():
    text = "ok \ud83d and more " * 50
    with Continuations() as scope:
        (excerpt,) = scope.fit([text], 150)
        assert read_all(scope, excerpt) == text


def test_a_handle_can_be_read_again():
    with Continuations() as scope:
        (excerpt,) = scope.fit(["0123456789" * 100], 150)
        assert scope.read(excerpt.handle, 200) == scope.read(excerpt.handle, 200)


def test_foreign_changed_and_expired_handles_are_refused():
    with Continuations() as scope, Continuations() as other:
        (excerpt,) = scope.fit(["ç" * 1000], 150)
        other.fit(["ç" * 1000], 150)
        token, _, place = excerpt.handle.rpartition(".")
        start = int(place)
        wrong = [
            "",
            ".",
            token,
            f"{token}.",
            f"{token}.-1",
            f"{token}.0",  # before the part that is kept
            f"{token}.{start - 2}",
            f"{token}.{start + 1}",  # in the middle of a character
            f"{token}.2000",
            f"{token}.{'9' * 5000}",
            f"{token}. {start}",
            f"{token}.0{start}",
            f"{token}.{start}\n",
            f"{token}.²",
            f"{token[:-1]}.{start}",
        ]
        for handle in wrong:
            with pytest.raises(UnknownHandle):
                scope.read(handle, 500)
        with pytest.raises(UnknownHandle):
            other.read(excerpt.handle, 500)
        assert scope.read(f"{token}.{start + 2}", 500).start == start + 2
        scope.close()
        with pytest.raises(UnknownHandle):
            scope.read(excerpt.handle, 500)
        assert scope.stored == 0


def test_what_is_kept_is_bounded_and_never_thrown_out():
    with Continuations(max_stored=1000) as scope:
        (first,) = scope.fit(["a" * 1000], 200)
        assert scope.stored == 1000 - first.end
        (second,) = scope.fit(["b" * 1000], 200)
        assert second.handle is None and not second.complete
        assert str(second).endswith("of 1000; the rest was not kept]") and size(second) <= 200
        assert scope.stored <= 1000
        assert read_all(scope, first) == "a" * 1000
        (third,) = scope.fit(["c" * 220], 200)  # a small one still finds room
        assert third.handle is not None and scope.stored <= 1000


def test_a_budget_that_is_too_small_is_refused_and_keeps_nothing():
    with Continuations() as scope:
        for texts, budget in ((["x" * 1000], 50), (["x" * 1000] * 10, 500), (["x"], 0)):
            with pytest.raises(ValueError, match="too few"):
                scope.fit(texts, budget)
        assert scope.stored == 0
        (excerpt,) = scope.fit(["x" * 1000], 100)
        with pytest.raises(ValueError, match="too few"):
            scope.read(excerpt.handle, 20)
    with pytest.raises(ValueError, match="max_stored"):
        Continuations(max_stored=-1)


def test_a_closed_conversation_takes_nothing_new():
    scope = Continuations()
    scope.close()
    scope.close()
    assert scope.fit(["short"], 100) == [Excerpt("short", 0, 5, 5)]
    with pytest.raises(RuntimeError, match="closed"):
        scope.fit(["x" * 1000], 100)
    assert scope.stored == 0


def test_threads_share_the_limit():
    scope, errors, barrier = Continuations(max_stored=20_000), [], threading.Barrier(4, timeout=5)

    def work(letter):
        try:
            barrier.wait()
            for _ in range(20):
                (excerpt,) = scope.fit([letter * 1000], 200)
                if excerpt.handle:
                    assert read_all(scope, excerpt) == letter * 1000
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(c,), daemon=True) for c in "abcd"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    assert errors == []
    assert scope.stored == sum(len(rest.body) for rest in scope._rests.values()) <= 20_000


def test_the_benchmark_shows_a_bounded_response():
    load = SUITE.datasets["small"]()
    expected, result = (variant.run(load) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result)
    assert result.size() <= load.budget < expected.size()
