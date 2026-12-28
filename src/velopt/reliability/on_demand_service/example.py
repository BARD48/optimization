"""A small HTTP server that runs only while it is asked."""

from __future__ import annotations

import asyncio
import sys

from velopt.reliability.on_demand_service import OnDemandService

#: Stands for a heavy service: answers with the body of the request, or with its path in capitals.
SERVER = """
import socketserver, sys

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        request = self.rfile.readline().split()
        if not request:
            return
        size = 0
        while header := self.rfile.readline().strip().lower():
            if header.startswith(b"content-length:"):
                size = int(header.split(b":")[1])
        body = self.rfile.read(size) or request[1].upper()
        self.wfile.write(b"HTTP/1.0 200 OK\\r\\nContent-Length: %d\\r\\n\\r\\n" % len(body))
        self.wfile.write(body)

class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True

Server(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
"""


def server_command(port: int) -> list[str]:
    return [sys.executable, "-I", "-S", "-c", SERVER, str(port)]


async def request(port: int, path: str, body: bytes = b"") -> tuple[int, bytes]:
    """One HTTP request on a connection of its own: status and body."""
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    method = "POST" if body else "GET"
    head = f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Length: {len(body)}\r\n\r\n"
    writer.write(head.encode() + body)
    answer = await reader.read()
    writer.close()
    await writer.wait_closed()
    lines, _, content = answer.partition(b"\r\n\r\n")
    return int(lines.split()[1]), content


async def _run() -> None:
    async with OnDemandService(server_command, idle=0.05) as service:
        port = await service.listen()
        print(f"the relay listens; service running: {service.running}")
        answers = await asyncio.gather(*(request(port, f"/{name}") for name in "abc"))
        print(f"three requests at once: {answers}, starts: {service.starts}")
        while service.running:
            await asyncio.sleep(0.02)
        print("nobody asked for a while; service running: False")
        print(f"next request: {await request(port, '/again')}, starts: {service.starts}")
    print(f"closed; service running: {service.running}")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
