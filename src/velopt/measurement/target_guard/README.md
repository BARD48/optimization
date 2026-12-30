# Guard for harmful tools

`measurement.target_guard`

## Problem

A load generator or a tool that kills connections is started with the wrong address: an old
variable in the shell, a copied command, a local port that is a tunnel to a real system. The usual
protection is a `--force` flag that everybody has in their history, or a search for the word
`localhost`, which `http://localhost@shop.example` passes.

## When to use it

- A tool overloads, breaks, deletes or fills its target.
- Test systems and real ones can be reached from the same machine.
- You control the test system, so it can return a marker.

## Approach

Turn the question round. The tool does not search for signs of a real system. It refuses every
target that has not proved to be disposable. The address must have a plain form, all addresses
behind the name must be loopback ones, and the target itself must return a marker that exists in
throwaway set-ups only.

## Baseline implementation

[baseline.py](baseline.py) accepts an address that contains `localhost` or `127.0.0.1`, and every
address when `force` is set.

## Optimized implementation

[optimized.py](optimized.py):

1. The address must be `scheme://host:port` and nothing else. That rules out user names, queries,
   fragments, encoded characters, backslashes and white space without a list of tricks.
2. A host of digits must be four plain decimal numbers. `2130706433`, `127.1` and `0x7f.0.0.1` are
   refused, because programs read them in different ways.
3. The name is looked up once. One address that is no loopback address is enough to refuse. IPv4
   addresses written as IPv6 are unpacked first; `0.0.0.0` and `::` are refused.
4. `GET /.disposable` goes to the checked address itself: no proxy, no redirect, a limit for the
   size and one for the whole time. The answer must be the marker and nothing else.
5. The result holds the checked `ip`. A tool that connects to it cannot be led elsewhere by a later
   lookup.
6. `allow_host` replaces steps 3 and 4 for one host, which must be named in full. The result then
   says `overridden`.

## Usage

```python
import http.server
import threading

from velopt.measurement import TargetRefused, require_disposable

MARKER = "disposable: load tests may break this"


class TestServer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/.disposable" else 404)
        self.end_headers()
        if self.path == "/.disposable":  # serve this in throwaway set-ups only
            self.wfile.write(MARKER.encode())

    def log_message(self, *args):
        """Keep the output short."""


with http.server.ThreadingHTTPServer(("127.0.0.1", 0), TestServer) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    target = require_disposable(f"http://127.0.0.1:{server.server_port}", marker=MARKER)
    print("start the load against", target.ip)
    server.shutdown()

try:
    require_disposable("http://localhost@shop.example:80", marker=MARKER)
except TargetRefused as error:
    print("refused:", error)
```

For a target that does not speak HTTP, pass `ask=`: a function that gets `ip` and `port` and
returns the marker, for example from a table of a test database.

## Benchmark

```bash
velopt bench measurement.target_guard --quick
```

`real_hit` counts tools that were started against a system that is not disposable, `own_refused`
throwaway servers that were refused. Lookups and answers are simulated.

## Time complexity

O(a) requests for a host with a addresses, once at the start of the tool. In practice one or two.

## Space complexity

O(1): at most 16 KiB of an answer are read.

## Trade-offs

- The test system needs one more route or file. That is the point: without its cooperation, a
  tunnel to a real system looks like a local server.
- The guard says no to some harmless targets, such as a test system on another machine.
  **Fallback:** `allow_host="load-test-7"`. Let the person type the name. Do not fill it from the
  address, and do not keep it in a configuration file, or it becomes the flag again.
- [limit_probe](../limit_probe/README.md) is an example of a tool that needs such a guard.

## Limitations

- The marker proves only what you make it prove. If it is part of the image that also runs in
  production, it proves nothing. Set it from outside, in the throwaway set-up alone.
- The guard looks once, before the start. The tool must connect to `target.ip`, must not follow
  redirects and must not use a proxy from the environment.
- What stands behind a disposable server is not checked. A test server that is connected to a real
  database is not disposable.
- The answer must end with the end of the connection, as HTTP/1.0 demands. Only plain `http` is
  asked; other schemes need `ask`.
- `TargetRefused` is a `PermissionError`, and so an `OSError`. Do not call the guard inside a
  `try` that ignores those. `ValueError` for a marker shorter than 8 characters, an odd `path` or
  an `allow_host` that is not one plain host.
- It says where the tool will start, not where the run goes. To show that nothing outside was reached,
  sample the connection tables of all participants during the run and report the number of samples
  with the result. A connection shorter than the time between two samples can slip through.

## Tests

`tests/measurement/target_guard` tries misleading addresses, all unusual spellings of numbers and
IPv6 forms, names that lead elsewhere or to several places, and the override. Real servers on the
loopback interface answer with a redirect, too much, too slowly or not at all.
