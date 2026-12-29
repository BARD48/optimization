"""Send a file as base64 in JSON to a server on this machine, twice with the same bytes."""

from __future__ import annotations

import hashlib
import http.client
import logging
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from velopt.io.streamed_member import Member, Source, base64_body


class _Handler(BaseHTTPRequestHandler):
    timeout = 10

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        answer = f"{len(body)} {hashlib.sha256(body).hexdigest()[:16]}".encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    def log_message(self, format: str, *args: object) -> None:
        logging.getLogger(__name__).debug(format, *args)


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, args=(0.02,))
    thread.start()
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scan.bin"
            path.write_bytes(bytes(range(256)) * 4000)
            body = base64_body({"name": path.name, "data": Member()}, Source.from_path(path))
            print(f"declared length: {body.length}")
            for attempt in (1, 2):
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                try:
                    connection.request("POST", "/", body=body, headers=body.headers)
                    print(
                        f"attempt {attempt}, received: {connection.getresponse().read().decode()}"
                    )
                finally:
                    connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
