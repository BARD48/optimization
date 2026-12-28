"""A faster way to add up prices, tried in the shadow before anybody gets a wrong bill."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from velopt.measurement.shadow_compare import ShadowDifference, ShadowRunner


def total(prices: list[str]) -> str:
    exact = sum(map(Decimal, prices), Decimal(0))
    return str(exact.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def faster_total(prices: list[str]) -> str:
    return f"{sum(map(float, prices)):.2f}"


def report(difference: ShadowDifference) -> None:
    print(f"  differs for {difference.args[0]}: {difference.old} and {difference.new}")


def main() -> None:
    bills = [["1.10", "2.20"], ["1.005"], ["19.99", "0.01"], ["2.675"], ["12.5", "0.25"]]
    end = datetime.now(UTC) + timedelta(days=14)
    with ShadowRunner(total, faster_total, until=end, sample=1, on_difference=report) as shadowed:
        returned = [shadowed(prices) for prices in bills]
    print("returned:", returned)
    print(shadowed.counts)


if __name__ == "__main__":
    main()
