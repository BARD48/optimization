"""The usual way: each pool is looked at by itself, and each one fits."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.database.connection_budget.optimized import Budget, Finding, Use


def check_each_pool(uses: Iterable[Use], budget: Budget) -> list[Finding]:
    """Compare every pool's own maximum with the limits. Copies of the process are forgotten."""
    findings = []
    for use in uses:
        limits = {"server": budget.server - budget.reserved}
        if use.role is not None and use.role in budget.roles:
            limits[f"role {use.role}"] = budget.roles[use.role]
        findings += [
            Finding(limit, allowed, use.ceiling, ((use.name, use.ceiling),))
            for limit, allowed in limits.items()
            if use.ceiling > allowed
        ]
    return findings
