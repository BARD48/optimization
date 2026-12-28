"""Judge a sample of a uniform group and apply the verdict to the rest, with checks."""

from velopt.concurrency.group_verdict.optimized import GroupVerdict, MemberVerdict, most_dissent

__all__ = ["GroupVerdict", "MemberVerdict", "most_dissent"]
