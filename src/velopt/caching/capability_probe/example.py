"""One server knows an option, another does not, and a third one is broken."""

from __future__ import annotations

from velopt.caching.capability_probe import CapabilityMemory


class BadRequest(Exception):
    pass


def main() -> None:
    sent: list[str] = []

    def send(server: str, streaming: bool) -> str:
        sent.append(f"{server} {'with' if streaming else 'without'}")
        if server == "broken" or (server == "old" and streaming):
            raise BadRequest(server)
        return "ok"

    memory = CapabilityMemory(lambda error: isinstance(error, BadRequest))

    def ask(server: str) -> str:
        return memory.call(
            server, "streaming", lambda: send(server, True), lambda: send(server, False)
        )

    for server in ("new", "old", "broken"):
        sent.clear()
        answers = []
        for _ in range(3):
            try:
                answers.append(ask(server))
            except BadRequest:
                answers.append("error")
        print(f"{server}: {answers}")
        print(f"  sent: {', '.join(sent)}")
    print(f"remembered as unsupported: {len(memory)} (the broken server proves nothing)")


if __name__ == "__main__":
    main()
