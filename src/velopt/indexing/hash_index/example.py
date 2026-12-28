"""Orders of a customer: read the whole list, or ask an index that changes with the list."""

from __future__ import annotations

from operator import itemgetter

from velopt.indexing.hash_index import RecordIndex, baseline


def main() -> None:
    orders = [
        {"number": 1, "customer": "ada"},
        {"number": 2, "customer": "bob"},
        {"number": 3, "customer": "ada"},
        {"number": 4, "customer": "eve"},
    ]
    customer = itemgetter("customer")
    index = RecordIndex(orders, customer)
    same = index.find("ada") == baseline.find(orders, customer, "ada")
    print(f"ada, by index:   {[order['number'] for order in index.find('ada')]}")
    print(f"same as a scan:  {same}")
    position = index.add({"number": 5, "customer": "ada"})
    index.remove(0)
    print(f"after a change:  {[order['number'] for order in index.find('ada')]}")
    print(f"ada or eve:      {[order['number'] for order in index.find_any(['eve', 'ada'])]}")
    print(f"position of the new order: {position}")


if __name__ == "__main__":
    main()
