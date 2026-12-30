"""Two servers and four clients. One server is stopped while requests keep coming."""

from __future__ import annotations

import collections
import logging
import threading

from velopt.reliability.drain_without_reuse import DrainingHandler, DrainingServer, ReplicaClient


def main() -> None:
    runs: collections.Counter[str] = collections.Counter()
    half_done = threading.Event()

    class Handler(DrainingHandler):
        def do_POST(self) -> None:
            order = self.rfile.read(int(self.headers["Content-Length"])).decode()
            runs[order] += 1
            if len(runs) == 40:
                half_done.set()
            self.send_response(200)
            self.send_header("Content-Length", "4")
            self.end_headers()
            self.wfile.write(b"done")

        def log_message(self, format: str, *args: object) -> None:
            logging.getLogger(__name__).debug(format, *args)

    first, second = (DrainingServer(("127.0.0.1", 0), Handler).start() for _ in range(2))
    client = ReplicaClient(
        [first.server_address, second.server_address], max_idle=0.1, connect_timeout=0.3
    )
    answers = []

    def buy(customer: int) -> None:
        for number in range(20):
            reply = client.request("POST", "/orders", f"{customer}/{number}".encode())
            answers.append(reply.body)

    customers = [threading.Thread(target=buy, args=(customer,)) for customer in range(4)]
    for thread in customers:
        thread.start()
    half_done.wait(10)
    report = first.drain(announce=0.1, linger=0.2, limit=5)
    for thread in customers:
        thread.join()
    client.close()
    second.drain(announce=0, linger=0, limit=5)
    print(f"{answers.count(b'done')} of 80 orders answered")
    print(f"orders that ran twice: {sum(count > 1 for count in runs.values())}")
    print(f"requests cut by the stop: {report.cut}")


if __name__ == "__main__":
    main()
