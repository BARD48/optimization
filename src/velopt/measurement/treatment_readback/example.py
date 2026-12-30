"""Three arms of a comparison, and only one of them ran as planned."""

from __future__ import annotations

from velopt.measurement.treatment_readback import verified_arm


class Server:
    """Accepts any number of workers and silently uses at most 16."""

    def __init__(self) -> None:
        self.workers = 4

    def configure(self, workers: int) -> None:
        self.workers = min(workers, 16)


def main() -> None:
    server = Server()
    for wanted in (8, 32, 12):
        with verified_arm(wanted, lambda: server.workers, apply=server.configure) as arm:
            for batch in range(4):
                if wanted == 12 and batch == 2:
                    server.workers = 4  # somebody reloads the configuration
                arm.check()
        print(f"arm with {wanted} workers: {'valid' if arm.valid else 'VOID'}")
        for problem in arm.problems:
            print("  ", problem)


if __name__ == "__main__":
    main()
