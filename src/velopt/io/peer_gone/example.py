"""Three requests wait; one client leaves before its turn."""

from __future__ import annotations

import socket

from velopt.io.peer_gone import answer_waiting, peer_closed


def main() -> None:
    pairs = {name: socket.socketpair() for name in ("anna", "ben", "carla")}
    clients = {name: client for name, (client, _) in pairs.items()}
    waiting = [(server, name) for name, (_, server) in pairs.items()]
    try:
        clients["anna"].sendall(b"more data")
        clients["ben"].close()

        def work(name: str) -> bytes:
            print(f"working for {name}")
            return f"answer for {name}".encode()

        for server, answer in answer_waiting(waiting, work):
            server.sendall(answer)
        print("anna received:", clients["anna"].recv(100))
        print("her data still waits:", pairs["anna"][1].recv(100))
        print("ben gone:", peer_closed(pairs["ben"][1]))
    finally:
        for client, server in pairs.values():
            client.close()
            server.close()


if __name__ == "__main__":
    main()
