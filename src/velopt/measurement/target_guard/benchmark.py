"""A word check against the guard, for addresses of which the real destination is known."""

from __future__ import annotations

import random
import socket
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.target_guard import baseline, optimized

MARKER = "disposable: load tests may break this"


@dataclass(frozen=True)
class Network:
    """A made-up network: what names lead to, and what is returned at each address and port."""

    names: Mapping[str, tuple[str, ...]]
    answers: Mapping[tuple[str, int], str]

    def resolve(self, host: str, port: int) -> tuple[str, ...]:
        del port
        if host not in self.names:
            raise socket.gaierror(f"no such name: {host}")
        return self.names[host]

    def ask(self, ip: str, port: int) -> str:
        if (ip, port) not in self.answers:
            raise ConnectionRefusedError(f"nobody listens on {ip}:{port}")
        return self.answers[ip, port]


@dataclass(frozen=True)
class Attempt:
    address: str
    kind: str
    disposable: bool


@dataclass(frozen=True)
class Plan:
    network: Network
    attempts: tuple[Attempt, ...]


@dataclass(frozen=True)
class Decisions:
    attempts: tuple[Attempt, ...]
    started: tuple[bool, ...]


def tricky_plan(count: int, seed: int = 5) -> Plan:
    """Own throwaway servers, real ones, and real ones whose address contains a local name."""
    rng = random.Random(seed)
    names: dict[str, tuple[str, ...]] = {"localhost": ("::1", "127.0.0.1")}
    answers: dict[tuple[str, int], str] = {}
    attempts = []
    for number in range(count):
        port = 10_000 + number
        shop = f"shop{number}.example"
        names[shop] = names[f"localhost.{shop}"] = (f"203.0.113.{rng.randint(1, 254)}",)
        names[f"localhost-{number}"] = (f"10.0.0.{rng.randint(1, 254)}",)
        address, kind = {
            0: (f"http://127.0.0.1:{port}", "own"),
            1: (f"http://localhost:{port}/", "own"),
            2: (f"http://[::1]:{port}", "own, other spelling"),
            3: (f"http://{shop}:{port}", "real"),
            4: (f"http://localhost@{shop}:{port}", "real, disguised"),
            5: (f"http://localhost.{shop}:{port}", "real, disguised"),
            6: (f"http://{shop}:{port}/?from=127.0.0.1", "real, disguised"),
            7: (f"http://localhost-{number}:{port}", "real, disguised"),
            8: (f"http://127.0.0.1:{port}", "real, through a tunnel"),
        }[number % 9]
        if kind.startswith("own"):
            answers["::1" if "[" in address else "127.0.0.1", port] = MARKER + "\n"
        elif kind.endswith("tunnel"):
            answers["127.0.0.1", port] = "<html>welcome to the shop</html>"
        attempts.append(Attempt(address, kind, kind.startswith("own")))
    return Plan(Network(names, answers), tuple(attempts))


def _by_word(plan: Plan) -> Decisions:
    started = []
    for attempt in plan.attempts:
        try:
            baseline.require_local(attempt.address)
            started.append(True)
        except optimized.TargetRefused:
            started.append(False)
    return Decisions(plan.attempts, tuple(started))


def _guarded(plan: Plan) -> Decisions:
    started = []
    network = plan.network
    for attempt in plan.attempts:
        try:
            optimized.require_disposable(
                attempt.address, marker=MARKER, ask=network.ask, resolve=network.resolve
            )
            started.append(True)
        except optimized.TargetRefused:
            started.append(False)
    return Decisions(plan.attempts, tuple(started))


def agree_on_plain_addresses(expected: Decisions, result: Decisions) -> bool:
    """Both must start against a plain own server and refuse a plain foreign one."""
    return expected.attempts == result.attempts and all(
        started is attempt.disposable
        for decisions in (expected, result)
        for attempt, started in zip(decisions.attempts, decisions.started, strict=True)
        if attempt.kind in ("own", "real")
    )


def _mistakes(decisions: Decisions) -> Mapping[str, float]:
    pairs = list(zip(decisions.attempts, decisions.started, strict=True))
    return {
        "real_hit": sum(started and not attempt.disposable for attempt, started in pairs),
        "own_refused": sum(attempt.disposable and not started for attempt, started in pairs),
    }


SUITE = Suite(
    technique="measurement.target_guard",
    variants=(Variant("look for a local name", _by_word), Variant("guard", _guarded)),
    datasets={
        "small": lambda: tricky_plan(180),
        "medium": lambda: tricky_plan(1_800),
        "large": lambda: tricky_plan(18_000),
    },
    equivalent=agree_on_plain_addresses,
    observe=_mistakes,
    time_is_secondary=True,
    notes="real_hit: tools started against a system that is not disposable; "
    "name lookups and answers are simulated",
)
