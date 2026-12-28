"""One replica of two is starting up. A client posts an order five times."""

from __future__ import annotations

from velopt.reliability.hand_back_unread import Balancer
from velopt.reliability.hand_back_unread.baseline import RoundRobin
from velopt.reliability.hand_back_unread.benchmark import Replica


def main() -> None:
    replicas = [Replica(), Replica(ready=False)]
    try:
        addresses = [replica.address for replica in replicas]
        for name, balancer in (("usual", RoundRobin(addresses)), ("asks on", Balancer(addresses))):
            answers = [balancer.request("POST", "/orders", b"order" * 100) for _ in range(5)]
            print(f"{name:>8}: status {[answer.status for answer in answers]}")
            print(f"{'':>8}  attempts {[answer.attempts for answer in answers]}")
        replicas[0].ready = False
        before = sum(replica.served for replica in replicas)
        answer = Balancer(addresses).request("POST", "/orders", b"order")
        after = sum(replica.served for replica in replicas)
        print(f"nobody ready: the last choice still answers {answer.status}, run {after - before}x")
    finally:
        for replica in replicas:
            replica.close()


if __name__ == "__main__":
    main()
