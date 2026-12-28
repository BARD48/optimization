"""A guard in front of a load tool, tried on a throwaway server and on addresses that mislead."""

from __future__ import annotations

from velopt.bench.servers import LocalServer
from velopt.measurement.target_guard import TargetRefused, baseline, require_disposable
from velopt.measurement.target_guard.benchmark import MARKER, Network


def main() -> None:
    shop = LocalServer(lambda request: b"welcome to the shop")
    with LocalServer(lambda request: MARKER.encode()) as own, shop as tunnel:
        network = Network(names={"localhost.shop.example": ("203.0.113.7",)}, answers={})
        addresses = {
            "a throwaway server": own.url(),
            "a tunnel to a real one": tunnel.url(),
            "a user name in front": "http://localhost@shop.example:8080",
            "a longer name": "http://localhost.shop.example:8080",
        }
        for label, address in addresses.items():
            try:
                baseline.require_local(address)
                usual = "starts"
            except TargetRefused:
                usual = "refuses"
            try:
                target = require_disposable(address, marker=MARKER, resolve=network.resolve)
                guarded = f"starts against {target.ip}"
            except TargetRefused as error:
                guarded = f"refuses: {error}"
            print(f"{label}: the word check {usual}; the guard {guarded}")


if __name__ == "__main__":
    main()
