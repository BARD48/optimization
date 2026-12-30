"""A refund waits for a manager while nothing is held, also across a restart."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from velopt.reliability.park_for_decision import Action, DecisionStore, NotEntitled, NotWaiting


def main() -> None:
    paid: list[Any] = []

    def refund(order: Any) -> str:
        paid.append(order)
        return "refunded"

    actions = {"refund": Action(refund, "refund-v1")}
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "decisions.db"
        with DecisionStore(file, actions) as store:
            shown = store.park("refund", {"order": 17, "cents": 990}, deciders={"ana"}, ttl=86400)
        print(f"parked: {shown.action} {shown.inputs}; the run has ended")
        with DecisionStore(file, actions) as store:  # another process, after a restart
            try:
                store.decide(shown.id, by="bob", approve=True, digest=shown.digest)
            except NotEntitled as refusal:
                print(f"refused: {refusal}")
            outcome = store.decide(shown.id, by="ana", approve=True, digest=shown.digest)
            print(f"decided by ana: {outcome.state}, {outcome.result}")
            try:
                store.decide(shown.id, by="ana", approve=True, digest=shown.digest)
            except NotWaiting as again:
                print(f"second answer: {again}")
    print(f"payments made: {len(paid)}")


if __name__ == "__main__":
    main()
