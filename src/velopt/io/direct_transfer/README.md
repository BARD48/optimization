# Direct transfer with signed links

`io.direct_transfer`

## Problem

Large files live in a store, and the application checks who may have them. So it fetches each file
and passes it on. Every byte crosses the network twice, and slow clients hold a connection, a
buffer and a worker of the application for as long as their download takes.

## When to use it

- Files are large, or clients are slow or many.
- The client can reach the store, and the store can run a small check for each request.
- It is acceptable that a permission ends some minutes after it was withdrawn.

## Approach

Separate the decision from the transfer. The application signs a link for one method, one object
and a short time. The client uses it with the store, which only checks the signature.

## Baseline implementation

[baseline.py](baseline.py) relays: `relay_download` passes a file on piece by piece, `relay_upload`
hands a received body to the store.

## Optimized implementation

[optimized.py](optimized.py):

- `sign_link` writes expiry, key id and limits into the query, and an HMAC-SHA-256 over the method,
  the encoded path and that query.
- `check_link` reads the fields, builds the link again with its own key, and compares the two in
  constant time. So there is exactly one valid spelling: changed, added, repeated or differently
  encoded parts are refused without a rule for each.
- Expiry, size and type are looked at after the signature. A forged link learns nothing.
- Several keys can be valid at a time, so a key can be replaced without breaking links in use.

If your store offers signed links of its own, use those. This module is for a store you write
yourself, or for a small file server.

## Usage

```python
import secrets
from urllib.parse import urlsplit

from velopt.io import LinkRefused, check_link, sign_link

key = secrets.token_bytes(32)  # shared by the application and the store

# in the application, after it has decided that this user may read the file
link = sign_link("https://files.example/", "reports/may.pdf", key_id="a", key=key, lifetime=300)

# in the store
parts = urlsplit(link)
target = f"{parts.path}?{parts.query}"  # method and target come from the request line
print(check_link("GET", target, keys={"a": key}).name)
try:
    check_link("DELETE", target, keys={"a": key})
except LinkRefused as refused:
    print(refused.reason)
```

| Argument | Meaning |
|---|---|
| `lifetime` | seconds until the link ends, and until a withdrawn permission takes effect |
| `max_bytes`, `content_type` | limits for `PUT` and `POST`; the store passes what the request declared |
| `keys` | key id to key; keep the old key until its last link has expired |
| `prefix` | path of the store's address, taken off the name |

## Benchmark

```bash
velopt bench io.direct_transfer --quick
```

Clients download files and upload copies, through the application and with links. The downloaded
bytes and the content of the store must be equal. `bytes_through_application` is what the
application had to carry.

## Time complexity

Two hashes over a short text for each link, whatever the size of the file. The relay moves
O(size) bytes through the application.

## Space complexity

O(1) in the application. The relay holds a piece for each download, and often a whole upload.

## Trade-offs

- The client makes two requests, one for the link and one for the file. For small files the relay is
  simpler and no slower.
- The application no longer sees whether a transfer finished. The store has to report it, or the
  client confirms.
- Limits such as downloads per user move to the moment of signing.

## Limitations

- **A link cannot be withdrawn, and it works for anyone who has it, more than once.** It ends with
  its lifetime, or when its key is removed. Keep lifetimes short, and keep links out of logs and
  referrers.
- The host is not part of the signature, because proxies change it. Give each store its own key.
- `max_bytes` checks the declared size. The store must not read more than was declared, and must
  refuse an upload without a length.
- Names are compared as they are: two Unicode spellings of the same letters are two objects.
- The clocks of application and store must agree to a few seconds.
- Serve files of strangers from a host of their own, so that a page among them cannot act in the
  name of your application.
- `LinkRefused` carries a reason for the log. `ValueError` for wrong arguments, unclear names and
  keys below 16 bytes. The functions keep no state: safe for threads and async code.

## Tests

`tests/io/direct_transfer` covers names of every kind, a change at each position of a link, other
methods, objects, stores and keys, expiry at its second, limits of uploads, key rotation,
nonsense input, a real client, and the bytes the application carries.
