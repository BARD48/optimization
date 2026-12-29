"""Three sentences, a murmur from the next room, and a fourth sentence."""

from __future__ import annotations

from velopt.concurrency.learned_level_gate import LevelGate


def main() -> None:
    gate: LevelGate[str] = LevelGate(quiet=0.03, hang=4)
    heard: list[str] = []
    runs = [("one", 0.6), ("two", 0.5), ("three", 0.7), ("murmur", 0.1), ("four", 0.6)]
    for name, level in runs:
        for _ in range(10):
            heard += gate.push(level, name)
        for _ in range(10):
            heard += gate.push(0.01, "")
    print([name for name in dict.fromkeys(heard) if name])
    print(gate.counts)


if __name__ == "__main__":
    main()
