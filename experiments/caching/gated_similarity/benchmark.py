"""Questions about devices in several wordings, with opposites and numbers among them."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from experiments.caching.gated_similarity.baseline import ExactAnswers
from experiments.caching.gated_similarity.optimized import GatedAnswers, normalised
from velopt.bench import Suite, Variant

WORDINGS = {
    "enable": ("how do i enable device {}?", "how can i enable device {}?"),
    "disable": ("how do i disable device {}?", "how can i disable device {}?"),
    "price": ("what is the price of device {}?", "what is the price for device {}?"),
}
WORK = 300  # rounds of hashing for one answer
JUDGE = 100  # and for one decision of the judge


@dataclass(frozen=True)
class Questions:
    asked: list[str]
    meaning: dict[str, str]  # normalised question -> what it asks for


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    computed: int
    judged: int


def questions(count: int, devices: int, seed: int = 1) -> Questions:
    pick = random.Random(seed)
    asked, meaning = [], {}
    for _ in range(count):
        topic, device = pick.choice(list(WORDINGS)), pick.randrange(devices)
        question = pick.choice(WORDINGS[topic]).format(device)
        asked.append(question)
        meaning[normalised(question)] = f"{topic} {device}"
    return Questions(asked, meaning)


def _hash(text: str, rounds: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", text.encode(), b"", rounds).hex()


def _with(make: Callable[[Callable[[str, str], bool]], Any]) -> Callable[[Questions], Outcome]:
    def run(work: Questions) -> Outcome:
        computed = judged = 0

        def judge(new: str, known: str) -> bool:
            """Stands for a model: costs something, and is right."""
            nonlocal judged
            judged += 1
            _hash(new + known, JUDGE)
            return work.meaning[new] == work.meaning[known]

        cache, answers = make(judge), []
        for question in work.asked:
            answer = cache.get(question)
            if answer is None:
                computed += 1
                answer = _hash(work.meaning[normalised(question)], WORK)
                cache.set(question, answer)
            answers.append(answer)
        return Outcome(answers, computed, judged)

    return run


SUITE = Suite(
    technique="caching.gated_similarity",
    variants=(
        Variant("same question only", _with(lambda judge: ExactAnswers())),
        Variant("similar, rules, judge", _with(GatedAnswers)),
    ),
    datasets={
        "small": lambda: questions(100, 20),
        "medium": lambda: questions(500, 60),
        "large": lambda: questions(1_000, 100),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"computed": r.computed, "judged": r.judged},
    notes="the judge is always right here and costs a third of an answer; a real one is neither "
    "free nor always right",
)
