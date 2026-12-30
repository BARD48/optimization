"""Forty commands, of which a request needs one."""

from __future__ import annotations

from velopt.caching.progressive_catalogue import Catalogue, Option

ACTIONS = ("create", "list", "update", "delete", "export")
THINGS = ("invoice", "customer", "order", "project", "report", "contract", "ticket", "holiday")


def command(action: str, thing: str) -> Option:
    details = {
        "about": f"{action.capitalize()} one {thing} of the current team.",
        "arguments": {"id": "whole number", "fields": ["name", "date", "state"], "dry_run": False},
    }
    also = (f"remove {thing}",) if action == "delete" else ()
    return Option(f"{action}_{thing}", details, also)


def main() -> None:
    catalogue = Catalogue([command(a, t) for t in THINGS for a in ACTIONS], whole_below=1000)
    requests = ("Export the invoice of May", "Please remove that ticket", "What is new?")
    for request in requests:
        found = catalogue.select(request)
        print(f"{request:<26} -> {len(found.payload):>4} bytes, details of {list(found.chosen)}")
    small = Catalogue([command(a, "invoice") for a in ACTIONS], whole_below=1000)
    print(f"a catalogue of five is sent whole: {small.select('What is new?').whole}")
    print(f"exportInvoice -> {catalogue.lookup('exportInvoice').option is not None}")
    print(f"exprt_invoices -> did you mean {catalogue.lookup('exprt_invoices').suggestions[:2]}?")


if __name__ == "__main__":
    main()
