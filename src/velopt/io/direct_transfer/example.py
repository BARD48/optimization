"""A store that knows no users, and links that say what it may accept."""

from __future__ import annotations

import secrets
from urllib.parse import urlsplit

from velopt.bench.servers import LocalServer, Reply, Request, ask
from velopt.io.direct_transfer import LinkRefused, check_link, sign_link


def main() -> None:
    keys = {"2024-a": secrets.token_bytes(32)}
    files = {"reports/first quarter.txt": b"all is well"}

    def store(request: Request) -> Reply:
        """Only checks signatures. It could be another machine, or a small web server."""
        try:
            grant = check_link(
                request.method,
                request.path,
                keys=keys,
                size=len(request.body),
                content_type=request.headers.get("Content-Type"),
            )
        except LinkRefused as refused:
            return Reply(refused.reason.encode(), 403)
        if grant.method == "PUT":
            files[grant.name] = request.body
            return Reply(b"stored")
        return Reply(files[grant.name])

    with LocalServer(store) as server:
        # The application decides that this user may read this file, and signs. That is all it does.
        link = sign_link(
            server.url(), "reports/first quarter.txt", key_id="2024-a", key=keys["2024-a"]
        )
        print("path:", urlsplit(link).path)
        print("download:", ask(link).body)
        print("the same link for deleting:", ask(link, "DELETE").body)
        print("for another file:", ask(link.replace("first", "second")).body)

        upload = sign_link(
            server.url(),
            "in/photo.png",
            key_id="2024-a",
            key=keys["2024-a"],
            method="PUT",
            max_bytes=1000,
            content_type="image/png",
        )
        png = {"Content-Type": "image/png"}
        print("upload:", ask(upload, "PUT", png, b"x" * 1000).body)
        print("too large:", ask(upload, "PUT", png, b"x" * 1001).body)
        print("another type:", ask(upload, "PUT", {"Content-Type": "text/html"}, b"x").body)


if __name__ == "__main__":
    main()
