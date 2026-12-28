"""Make an over-full request smaller in ordered steps until its consumer accepts it."""

from velopt.reliability.degrade_in_order.optimized import (
    DegradeStep,
    Descent,
    Ladder,
    NothingLeft,
    RequestPart,
    notes_for_oldest,
    page_largest,
    stop_gathering,
)

__all__ = [
    "DegradeStep",
    "Descent",
    "Ladder",
    "NothingLeft",
    "RequestPart",
    "notes_for_oldest",
    "page_largest",
    "stop_gathering",
]
