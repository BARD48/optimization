"""Turn a sustained request rate into a number of people, with what it rests on."""

from velopt.measurement.people_from_rate.optimized import (
    PeopleEstimate,
    VoidEstimate,
    people_per_unit,
)

__all__ = ["PeopleEstimate", "VoidEstimate", "people_per_unit"]
