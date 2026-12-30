# Download with limits on size, silence and duration

`io.bounded_download`

## Problem

The server decides how much it sends, how fast, and where a redirect leads. A plain download
believes it: an endless answer fills the memory or the disk, a server that falls silent holds the
caller for ever, and a cut answer leaves half a file under the right name.

## When to use it

- Files come from addresses you do not control.
- A download must end, one way or the other, within a known time.

## Approach

Set a limit for each thing the server decides, check it while the bytes arrive, and let the file
appear only when it is complete.

## Baseline implementation

[baseline.py](baseline.py) opens the address with `urlopen`, reads the answer whole, then checks
its length and writes it. Its timeout bounds a single read, not the download.

## Optimized implementation

[optimized.py](optimized.py):

1. A declared size above `max_bytes` is refused before the body is read.
2. Without a declared size the bytes are counted; one byte beyond the limit ends the download.
3. Before each wait for the socket the time allowed is set anew: `stall`, or less when the
   `deadline` is nearer. This holds for the headers too, so a server that sends one byte now and
   then cannot stretch the download.
4. The body goes to a hidden file next to the target, hashed on the way, and is renamed at the
   end. A body shorter than declared, or cut in a chunk, is an error. On errors the file is gone.
5. Redirects are counted. From `https` to `http` is refused. To another host, port or scheme only
   `Accept`, `Accept-Encoding`, `Accept-Language` and `User-Agent` are sent on; any other header
   could hold a credential.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.bench.servers import LocalServer  # stands in for a real server
from velopt.io import DownloadTooLarge, download

with LocalServer(lambda request: b"report") as server, tempfile.TemporaryDirectory() as folder:
    target = Path(folder) / "report.txt"
    result = download(server.url("/report"), target, max_bytes=1_000_000, deadline=60, stall=10)
    print(result.size, result.sha256[:12], target.read_bytes())
    try:
        download(server.url("/report"), target, max_bytes=3)
    except DownloadTooLarge as error:
        print("refused:", str(error).split(": ")[1])
```

| Argument | Meaning |
|---|---|
| `max_bytes` | most bytes accepted, as sent |
| `deadline` | seconds for the whole download, redirects included |
| `stall` | seconds one wait for data may take |
| `max_redirects` | redirects followed; 0 follows none |
| `headers` | extra request headers |
| `tls` | an `ssl.SSLContext` |

## Benchmark

```bash
velopt bench io.bounded_download --quick
```

A local server offers some good files and one that is far longer than allowed and does not declare
it. Both variants must store the same files and refuse the same one. The peak of memory and the
bytes the server got rid of show the difference.

## Time complexity

O(bytes received), and never more than `max_bytes` plus what is on its way in socket buffers.

## Space complexity

O(block) of memory. The baseline holds the whole answer, also one it will refuse.

## Trade-offs

- For small files from a server you trust it does more steps than `urlopen` for the same result.
- One connection per file: nothing is reused between downloads.
- A deadline also ends a download that is slow but healthy. Choose it by size and slowest link.

## Limitations

- Looking up the host name is not bounded; the operating system decides. A host with several
  addresses gets the time for a connect for each.
- An answer without a length and without chunks (HTTP/1.0 style) ends when the connection closes,
  so a cut one cannot be told from a complete one.
- The bytes are stored as sent: a `Content-Encoding` is not undone, and `max_bytes` says nothing
  about the size after unpacking.
- **It does not judge where an address leads.** If users choose the address, check it and every
  redirect against your internal network; set `max_redirects=0` and follow them yourself.
- No proxies, cookies, resuming or retries. The file is not forced to disk with `fsync`.
- `DownloadError` and its kinds `DownloadTooLarge` and `DownloadTimeout`; errors of the disk are
  passed on; `ValueError` for wrong limits.
- Blocks its thread; in async code call it in one. Several threads may download at once.

## Tests

`tests/io/bounded_download` covers the size limit at n and n + 1 with and without a declared
length, refusal before the body, silent and dripping servers (body and headers) with a fake clock,
cut bodies, redirects and credentials, and that no partial file or connection is left.
