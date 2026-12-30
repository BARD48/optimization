"""Three questions through find, filter and rerank: where did the right passage go?"""

from __future__ import annotations

from velopt.measurement.first_loss_stage import SelectionCase, SelectionStage, first_loss


def case(
    right: str, found: str, filtered: str, reranked: str, group: str, run: int
) -> SelectionCase:
    return SelectionCase(
        right=[right.split("|")],
        stages=[
            SelectionStage("find", run, found.split(), limit=4),
            SelectionStage("filter", run, filtered.split()),
            SelectionStage("rerank", run, reranked.split(), limit=2),
        ],
        group=group,
    )


def main() -> None:
    cases = [
        case("a1|a2", "b c a2 d", "b a2 d", "a2 b d", "facts", 1),
        case("e", "f g h i e", "f g h i", "f g h i", "facts", 2),
        case("j", "k j l m", "k j l m", "k l j m", "tables", 3),
        case("n", "o p n q", "o p q", "o p q", "tables", 4),
    ]
    report = first_loss(cases)
    print(f"survived: {sum(report.survived.values())} of {sum(report.total.values())}")
    for loss in report.losses:
        rank = f" at rank {loss.rank}" if loss.rank else ""
        print(f"  case {loss.case} ({loss.group}): {loss.how}{rank}, stage {loss.stage}")
    print("per stage:", report.by_stage())


if __name__ == "__main__":
    main()
