"""Options of several requests, merged into the settings of a service."""

from __future__ import annotations

from dataclasses import dataclass, field

from velopt.reliability.fixed_limits import (
    OptionRefused,
    fixed,
    merge_options,
    only_down,
    only_up,
)


@dataclass(frozen=True)
class Network:
    timeout_s: float = only_down(30.0)
    hosts: frozenset[str] = only_down(frozenset({"files.example", "maps.example"}))


@dataclass(frozen=True)
class Settings:
    language: str = "en"
    max_rows: int = only_down(1000)
    hide_names: bool = only_up(True)
    region: str = fixed("north")
    network: Network = field(default_factory=Network)


OPTIONS = (
    {"language": "de", "max_rows": 50, "network": {"timeout_s": 5}},
    {"max_rows": 1_000_000},
    {"max_rows": True},
    {"hide_names": False},
    {"region": "south"},
    {"network": {"hosts": ["files.example", "evil.example"]}},
    {"network": {"timeout_s": float("nan")}},
    {"max_row": 10},
)


def main() -> None:
    for options in OPTIONS:
        try:
            merged = merge_options(Settings(), options)
        except OptionRefused as error:
            print("refused ", error)
        else:
            print("accepted", merged)


if __name__ == "__main__":
    main()
