"""Open pages in scopes, watch the count of open handles, and use a page too late."""

from __future__ import annotations

from velopt.bench.pdfs import make_pdf
from velopt.documents.close_handles import HandleClosed, open_document


def main() -> None:
    with open_document(make_pdf(["text", "text", "scan"])) as document:
        print("document open:       ", document.open_handles, "handle")
        with document.page(0) as first, document.page(1):
            print("two pages open:      ", document.open_handles, "handles")
        print("both pages closed:   ", document.open_handles, "handle")
        forgotten = document.page(2)
        print("one page left open:  ", document.open_handles, "handles")
    print("document closed:     ", document.open_handles, "handles")
    for page in (first, forgotten):
        try:
            page.native.get_size()
        except HandleClosed as error:
            print("used too late:       ", error)


if __name__ == "__main__":
    main()
