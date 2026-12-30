"""Three changes to a small project, and the tests that each of them needs."""

from __future__ import annotations

from velopt.measurement.affected_tests import SelectionRule, affected_tests, build_import_graph

PROJECT = {
    "shop/__init__.py": "",
    "shop/money.py": "",
    "shop/cart.py": "from shop import money",
    "shop/search.py": "",
    "tests/conftest.py": "",
    "tests/test_money.py": "from shop.money import *",
    "tests/test_cart.py": "def test_add():\n    from shop.cart import add",
    "tests/test_search.py": "import shop.search",
}


def main() -> None:
    graph = build_import_graph(PROJECT)
    rules = [SelectionRule("*.md"), SelectionRule("data/*.json", ("tests/test_search.py",))]
    for changed in (["shop/money.py"], ["data/words.json", "notes.md"], ["settings.toml"]):
        found = affected_tests(changed, graph, rules=rules)
        print(f"{', '.join(changed)}: {found.why}")
        if not found.everything:
            for test in found.tests:
                print(f"  {test}: {found.reasons[test]}")


if __name__ == "__main__":
    main()
