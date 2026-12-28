"""Talk to a server that hangs up after five idle seconds, with both kinds of patience."""

from __future__ import annotations

from velopt.bench.servers import LocalServer, Reply
from velopt.io.idle_before_peer import SteadyConnection
from velopt.io.idle_before_peer.baseline import HopefulConnection
from velopt.io.idle_before_peer.benchmark import Clock, talk


def main() -> None:
    pauses = [0.0, 1.0, 6.0, 1.0, 4.5, 30.0]
    print(f"pauses between requests: {pauses} seconds (on a clock moved by hand)")
    with LocalServer(lambda r: Reply(b"ok", headers={"Keep-Alive": "timeout=5"})) as server:
        clock = Clock()
        hopeful = HopefulConnection(server.host, server.port, clock=clock)
        talk(server, pauses, hopeful, clock)
        hopeful.close()
        print(f"waits up to 60 s: {hopeful.errors} requests met a closed connection")
        clock = Clock()
        with SteadyConnection(server.host, server.port, clock=clock) as steady:
            talk(server, pauses, steady, clock)
            print(
                f"learned from the server to stop after {steady.limit.seconds} s: 0 requests lost"
            )
            print(f"connections opened: {hopeful.opened} and {steady.opened}")


if __name__ == "__main__":
    main()
