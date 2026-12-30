"""A helper whose close fails is replaced all the same."""

from __future__ import annotations

from operator import methodcaller

from velopt.reliability.replace_despite_close_error import RenewingHelper


class Renderer:
    count = 0

    def __init__(self) -> None:
        Renderer.count += 1
        self.number = Renderer.count

    def render(self, page: int) -> str:
        return f"page {page} by renderer {self.number}"

    def close(self) -> None:
        raise OSError("the child is gone already")


def main() -> None:
    with RenewingHelper(Renderer, Renderer.close, max_uses=2) as renderer:
        for page in range(1, 6):
            print(renderer.call(methodcaller("render", page)))
        print(f"close failures recorded: {len(renderer.failures)}")


if __name__ == "__main__":
    main()
