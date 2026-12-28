"""Newton's method jumps between two points for ever, unless it starts somewhere else."""

from __future__ import annotations

from velopt.reliability.changed_retry import baseline, retry_with_change


def function(x: float) -> float:
    return x**3 - 2 * x + 2


def newton(start: float, steps: int) -> float:
    x = start
    for _ in range(steps):
        x -= function(x) / (3 * x**2 - 2)
    return x


def off_target(x: float) -> float:
    return 0 if abs(function(x)) < 1e-9 else 1


def main() -> None:
    settings = {"start": 0.0, "steps": 100}
    same = baseline.retry_same(newton, settings, signals=off_target)
    print(f"the same twice:       x = {same:.6f}, f(x) = {function(same):.6f}")
    kept = retry_with_change(newton, settings, change={"start": -3.0}, signals=off_target)
    print(f"with another start:   x = {kept.value:.6f}, f(x) = {function(kept.value):.6f}")
    print(f"runs: {kept.runs}, kept the changed one: {kept.changed}")


if __name__ == "__main__":
    main()
