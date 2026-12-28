"""A program with a busy thread and idle ones. Which function takes the time?"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

from velopt.measurement.stack_sampler import StackSampler


def parse(text: str) -> int:
    return sum(ord(letter) for letter in text)


def normalise(text: str) -> str:
    for _ in range(60):  # the surprise
        text = "".join(sorted(text, key=lambda letter: (ord(letter) * 7) % 31))
    return text


def handle(stop: threading.Event) -> None:
    while not stop.is_set():
        parse(normalise("a made-up line of text " * 4))


def main() -> None:
    stop = threading.Event()
    with ThreadPoolExecutor(4) as pool, StackSampler(interval=0.002) as sampler:
        for _ in range(4):
            pool.submit(int)  # three of the pool's threads will only wait
        work = pool.submit(handle, stop)
        threading.Event().wait(0.6)
        stop.set()
        work.result()
    report = sampler.report()
    print(f"stacks at work: {report.busy}, waiting and left out: {report.idle}")
    print("own share  with calls  function")
    for name in ("handle", "normalise", "parse"):
        share = report.of(name)
        if share is not None:
            print(f"{share.own:9.0%}  {share.inclusive:10.0%}  {name}")


if __name__ == "__main__":
    main()
