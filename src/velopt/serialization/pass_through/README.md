# Forwarding a JSON body unchanged

`serialization.pass_through`

## Problem

A gateway decodes a request to look at two or three members, then encodes the whole document again
and sends it on. Most bodies did not change. Encoding them costs as much time as decoding, and the
receiver gets other bytes than the sender wrote: other spacing, other escapes, other number texts.

## When to use it

- A proxy, a queue worker or a webhook relay reads a body, checks it and passes it on.
- Changes are rare or small, for example a limit that must not exceed a maximum.
- A signature or a hash covers the original bytes.

## Approach

Decode once, apply the changes that are really changes, and check the result. If nothing changed, send
the bytes that arrived. Encode only when a member differs.

One danger must be handled: the sent bytes have to mean to the receiver what they meant to the check.
If a name appears twice, parsers disagree about which value counts. Such a body is written again, so
that only the checked value is left.

## Baseline implementation

[baseline.py](baseline.py) is `json.loads`, the check, and `json.dumps` for every body.

## Optimized implementation

[optimized.py](optimized.py):

1. Decodes with a hook that notices repeated names in any object.
2. Compares each wanted member with the present one, including its type: `1` and `true` differ.
3. Runs the check on the object as it will be sent.
4. Returns the original bytes if nothing changed, no name is repeated, and the bytes are plain UTF-8.
   Otherwise it returns a new compact body.

## Usage

```python
from velopt.serialization import forward_body


def check(document):
    if document.get("mode") != "read":
        raise ValueError("only reading is allowed")


body = b'{ "mode": "read",  "limit": 5 }'
assert forward_body(body, {"limit": 5}, check=check) is body
assert forward_body(body, {"limit": 3}, check=check) == b'{"mode":"read","limit":3}'
```

| Argument | Meaning |
|---|---|
| `body` | the received bytes, a JSON object |
| `changes` | top-level members and the values they must have |
| `check` | receives the object after the changes; raises to refuse it |

Run the example with `velopt demo serialization.pass_through`.

## Benchmark

```bash
velopt bench serialization.pass_through --quick
```

One body in ten must change. The documents sent are compared after decoding, and the benchmark also
reports how many bodies kept their original bytes.

## Time complexity

O(n) in the size of the body for both. The baseline reads and writes every byte; this reads it, and
writes only what changed.

## Space complexity

The decoded document, as for the baseline, but no second copy of the body.

## Trade-offs

- The hook for repeated names is a Python call for each object. For a document of very many tiny objects
  it takes back a part of the gain.
- When nearly every body changes, there is nothing to save, and `json.dumps` alone is simpler.
- If one member decides, and the document is large, `serialization.extract_field` avoids decoding
  the rest, but it does not notice repeated names inside other members.

## Limitations

- Changes replace or add top-level members. They do not remove or merge.
- `NaN` and `Infinity`, which Python's decoder accepts, are passed on, as the baseline does. Refuse them
  in `check` if the receiver is strict.
- `check` must not modify the object: with unchanged bytes, its modification would not be sent.
- Errors: `ValueError` for a body that is not a JSON object, `RecursionError` for very deep nesting, and
  whatever `check` raises. Nothing is returned then.
- It keeps no state, so threads can share it. It does not wait.

## Tests

`tests/serialization/pass_through` proves that unchanged bodies keep their bytes, that changed ones equal
`json.loads` plus `json.dumps`, that the check sees what a strict or first-value parser would read from
the sent bytes, and covers repeated names, other encodings, types and errors.
