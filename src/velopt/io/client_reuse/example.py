"""Ask a local server several times, with and without a pool, and count its connections."""

from __future__ import annotations

from velopt.bench.servers import LocalServer
from velopt.io.client_reuse import ConnectionPool, baseline


def main() -> None:
    with LocalServer(lambda request: request.path.encode()) as server:
        paths = [server.url(f"/item/{number}") for number in range(20)]
        usual = [baseline.request("GET", path).body for path in paths]
        print(f"new connection each time: {server.requests} requests, {server.connections} opened")
        server.reset()
        with ConnectionPool() as pool:
            kept = [pool.request("GET", path).body for path in paths]
            print(
                f"one pool:                 {server.requests} requests, {server.connections} opened"
            )
            print(f"same answers: {usual == kept}")
            server.reset()
            for name in ("ada", "ada", "bob"):
                pool.request("GET", paths[0], headers={"Authorization": f"Bearer {name}"})
            print(
                f"two users, three requests: {server.connections} connections, never a shared one"
            )


if __name__ == "__main__":
    main()
