import inspect

import pytest

from experiments.caching.gated_similarity import GatedAnswers
from experiments.caching.gated_similarity.baseline import ExactAnswers
from experiments.caching.gated_similarity.optimized import _similarity, normalised

KNOWN = "How do I enable the alarm after 10 minutes?"
REWORDED = "How could I enable the alarm after 10 minutes?"
DIFFERENT = [
    "How do I disable the alarm after 10 minutes?",
    "How do I enable the alarm before 10 minutes?",
    "How do I enable the alarm after 15 minutes?",
    "How do I enable the alarm after 1.0 minutes?",
    "How do I enable the alarm after -10 minutes?",
    "How do I not enable the alarm after 10 minutes?",
    "How do I never enable the alarm after 10 minutes?",
    "How don't I enable the alarm after 10 minutes?",
    "How do I enable the alarm after two minutes?",
    "How do I enable the alarm after 10% minutes?",
]


class Judge:
    def __init__(self, verdict=True):
        self.verdict = verdict
        self.asked = []

    def __call__(self, new, known):
        self.asked.append((new, known))
        if isinstance(self.verdict, Exception):
            raise self.verdict
        return self.verdict


def nearness(one, other):
    reader = GatedAnswers()
    return _similarity(*(reader._read(normalised(text)).pieces for text in (one, other)))


def test_similarity_alone_would_confuse_opposites():
    """The reason for the rules: what means something else is nearer than what means the same."""
    harmless = nearness(KNOWN, "What must I do to enable the alarm after 10 minutes?")
    assert all(nearness(KNOWN, other) > harmless for other in DIFFERENT)
    assert nearness(KNOWN, KNOWN) == 1
    assert nearness("abc", "xyz") == 0


@pytest.mark.parametrize("question", DIFFERENT)
def test_the_rules_refuse_even_if_the_judge_would_not(question):
    judge = Judge(True)
    answers = GatedAnswers(judge, threshold=0.01)
    answers.set(KNOWN, "green button")
    assert answers.get(question) is None
    assert judge.asked == []


def test_the_order_of_numbers_matters():
    judge = Judge(True)
    answers = GatedAnswers(judge, threshold=0.01)
    answers.set("convert from 5 to 10", "a")
    assert answers.get("convert from 10 to 5") is None
    answers.set("is 3 < 4", "b")
    assert answers.get("is 3 > 4") is None and judge.asked == []


def test_a_rewording_is_reused_if_the_judge_agrees():
    judge = Judge(True)
    answers = GatedAnswers(judge)
    answers.set(KNOWN, "green button")
    assert answers.get(REWORDED) == "green button"
    assert judge.asked == [(normalised(REWORDED), normalised(KNOWN))]
    assert answers.stats() == {
        "entries": 1,
        "equal": 0,
        "similar": 1,
        "judge_said_no": 0,
        "misses": 0,
    }


@pytest.mark.parametrize("verdict", [False, None, "yes", 1, RuntimeError("no answer")])
def test_anything_but_true_is_a_miss(verdict):
    judge = Judge(verdict)
    answers = GatedAnswers(judge)
    answers.set(KNOWN, "green button")
    assert answers.get(REWORDED, "nothing") == "nothing"
    assert len(judge.asked) == 1
    assert (answers.stats()["judge_said_no"], answers.stats()["misses"]) == (1, 1)


def test_without_a_judge_only_the_same_question_counts():
    answers, usual = GatedAnswers(), ExactAnswers()
    for cache in (answers, usual):
        cache.set(KNOWN, "green button")
        assert cache.get("  how DO i enable the\talarm after 10 minutes ") == "green button"
        assert cache.get(REWORDED) is None


def test_similarity_without_the_gates_is_not_offered():
    options = inspect.signature(GatedAnswers.__init__).parameters
    assert options["judge"].default is None
    assert not [name for name in options if "rule" in name or "gate" in name]


def test_the_judge_sees_only_the_nearest_candidate():
    judge = Judge(True)
    answers = GatedAnswers(judge, threshold=0.1)
    answers.set("the opening hours of the library", "far")
    answers.set("when does the library open on monday", "near")
    answers.set("when does the pool open on monday", "other")
    assert answers.get("when does the library open on mondays") == "near"
    assert len(judge.asked) == 1


def test_below_the_threshold_nobody_is_asked():
    judge = Judge(True)
    answers = GatedAnswers(judge, threshold=0.9)
    answers.set(KNOWN, "green button")
    assert answers.get(REWORDED) is None and judge.asked == []


def test_names_pass_the_rules_so_the_judge_is_needed():
    judge = Judge(False)
    answers = GatedAnswers(judge, threshold=0.3)
    answers.set("how is the weather in Paris", "sunny")
    assert answers.get("how is the weather in Rome") is None
    assert len(judge.asked) == 1


def test_word_lists_of_another_language():
    judge = Judge(True)
    answers = GatedAnswers(
        judge,
        threshold=0.1,
        negations=["nicht"],
        opposites=[("ein", "aus")],
        number_words=["zwei"],
    )
    answers.set("wie schalte ich das licht ein", "a")
    for question in ("wie schalte ich das licht aus", "wie schalte ich das licht nicht ein"):
        assert answers.get(question) is None
    assert judge.asked == []
    assert answers.get("wie schalte ich denn das licht ein") == "a"


def test_empty_questions_none_and_unusual_characters():
    answers = GatedAnswers(Judge(True))
    for question in ("", "???", "\u4f60\u597d", "\U0001f600"):
        answers.set(question, None)
        assert answers.get(question, "missing") is None
    assert normalised("Can\u2019t  I?") == "can't i"
    assert normalised("e\u0301") == normalised("\u00e9")
    assert normalised("x\u00b2") != normalised("x2")


def test_the_oldest_entry_goes_and_wrong_limits():
    answers = GatedAnswers(max_entries=2)
    for name in ("a", "b", "c"):
        answers.set(name, name)
    assert [answers.get(name) for name in "abc"] == [None, "b", "c"]
    for options in ({"max_entries": 0}, {"threshold": 0}, {"threshold": 1.1}):
        with pytest.raises(ValueError, match="must be"):
            GatedAnswers(**options)
