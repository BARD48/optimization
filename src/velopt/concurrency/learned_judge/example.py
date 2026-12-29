"""Messages from two sources; the expert's old verdicts train a judge for the clear ones."""

from __future__ import annotations

import asyncio
import random

from velopt.concurrency.learned_judge import Case, LearnedJudge

BAD = ("prize", "winner", "casino")
PLAIN = ("meeting", "report", "lunch", "train", "garden", "invoice", "weather", "plan")


def message(number: int) -> Case:
    pick = random.Random(number)
    words = pick.sample(PLAIN, 4) + ([pick.choice(BAD)] if pick.random() < 0.4 else [])
    pick.shuffle(words)
    return Case(f"{' '.join(words)} ref{number}", pick.choice(["mail", "chat"]), key=str(number))


async def expert(case: Case) -> bool:
    return any(word in case.text for word in BAD)


async def demonstrate() -> None:
    judge = LearnedJudge(expert, version="rules 1", check_share=0.05)
    for number in range(2000):  # the log that is there already
        case = message(number)
        judge.add(case, await expert(case), version="rules 1")
    borders = judge.train()
    print(f"yes above {borders.yes_above:.2f}, no below {borders.no_below:.2f}")
    for number in range(2000, 2100):  # shadow: only records agreement
        await judge.judge(message(number))
    print("shadow:", judge.counts.shadow_disagreed, "of", judge.counts.shadow_confident, "differ")
    judge.go_live()
    for number in range(3000, 3500):
        await judge.judge(message(number))
    print(judge.counts)


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
