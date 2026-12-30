"""One known question and four new ones, with a judge that is far too kind."""

from __future__ import annotations

from experiments.caching.gated_similarity import GatedAnswers


def main() -> None:
    judged: list[str] = []

    def kind_judge(new: str, known: str) -> bool:
        judged.append(new)
        return True

    answers: GatedAnswers[str] = GatedAnswers(kind_judge)
    answers.set("How do I enable the alarm after 10 minutes?", "press the green button")
    for question in (
        "how do I enable the alarm after 10 minutes",
        "How can I enable the alarm after 10 minutes?",
        "How do I disable the alarm after 10 minutes?",
        "How do I enable the alarm after 15 minutes?",
        "How do I not enable the alarm after 10 minutes?",
    ):
        judged.clear()
        answer = answers.get(question, "computed anew")
        print(f"{question:<50}{answer:<24}{'judge was asked' if judged else ''}".rstrip())
    print("without a judge, only the same question is answered:")
    careful: GatedAnswers[str] = GatedAnswers()
    careful.set("How do I enable the alarm?", "press the green button")
    print(f"  {careful.get('How can I enable the alarm?', 'computed anew')}")


if __name__ == "__main__":
    main()
