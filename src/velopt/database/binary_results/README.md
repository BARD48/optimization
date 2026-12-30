# Large binary columns in the binary format

`database.binary_results`

## Problem

Drivers ask PostgreSQL for results in the text format. A `bytea` value, such as a stored file, an
image or a packed array, then travels as hexadecimal: twice its size. The server has to write those
digits, the client holds them and turns them back into bytes.

## When to use it

- A query returns large `bytea` values, or arrays of them.
- The other columns of that query are of types the driver can read in binary.

## Approach

The protocol can send each value in its binary form. Ask for it for the queries that fetch large
binary values, and only for those. It is off by default in psycopg, and stays off for everything
else here.

The format is one choice for the whole result. A type the driver does not know comes back as raw
`bytes` that look like an answer, so the column types must be checked.

## Baseline implementation

[baseline.py](baseline.py) runs the query as drivers do by default.

## Optimized implementation

[optimized.py](optimized.py), `fetch_binary`, asks for binary results and compares the types of the
columns with the binary loaders of the cursor before it reads a row. Another type raises
`UnreadableColumns`, which names them.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import fetch_binary

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    query = "SELECT decode(repeat('ab', %s), 'hex') AS data"
    print(len(fetch_binary(connection, query, [100_000])[0][0]))
```

## Benchmark

```bash
velopt bench database.binary_results --quick
```

Rows with one binary value each, fetched through a relay on 127.0.0.1 that counts what the server
sends (`bytes_received`). The rows must be equal. In the data set `tiny values` there is nothing to
gain. It needs a server and is skipped without one.

## Time complexity

O(bytes) in both, with about half the bytes of the values on the wire and no conversion to and from
digits.

## Space complexity

The client holds the result as it arrived, so about half as much for the binary values, beside the
Python objects made from it, which are the same.

## Trade-offs

- Small values gain nothing that could be measured. Numbers, times and arrays can even be longer
  in binary than in text.
- psycopg reads in binary: integers, floats, `numeric`, `boolean`, `bytea`, `text`, `varchar`,
  `char`, dates, times, `interval`, `uuid`, `json`, `jsonb`, network addresses, ranges and arrays
  of these.
- It does not read, without registration: enums and arrays of them, composite types, arrays of
  domains, `money`, `bit`, `macaddr`, `point`, `xml`, `tsvector`, `regclass`, `pg_lsn` and more.
  Cast such a column to `text`. Anonymous records are refused, because their fields would differ.
- A large value that is compressed well by TLS compression or a tunnel loses less in text than it
  seems.

## Limitations

- psycopg 3. One statement per call; a cursor that binds values in the program (`ClientCursor`)
  cannot ask for binary results.
- The check happens after the statement ran and its result arrived.
- The whole result is held in memory. Values of hundreds of megabytes are better read in pieces
  (`database.batched_cursor`, or `substring` over an uncompressed column).
- A connection belongs to one thread at a time.

## Tests

`tests/database/binary_results` compares values of many types in both formats, checks that every
type named as unreadable is refused and that a registered enum passes, and counts the bytes a
relay receives.
