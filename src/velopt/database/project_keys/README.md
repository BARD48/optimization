# Named keys instead of the whole document

`database.project_keys`

## Problem

A list view needs the title and the state of each document, which are two keys in a JSON column. The
usual query fetches the column. Every document is copied into Python and parsed into objects, and
all but two values are dropped.

## When to use it

- Documents with structure: many keys, nested lists, kilobytes and more.
- Only a few keys at the top level are needed.
- The set of keys is known when the query is written.

## Approach

Let the database extract the keys. That creates a new risk: code that later reads another key would
see it as missing. So the result knows which keys were asked for and refuses all others.

## Baseline implementation

[baseline.py](baseline.py) selects the column, parses it with `json.loads` and picks the keys.

## Optimized implementation

[optimized.py](optimized.py):

1. Asks for all keys with one `json_extract` call, whose answer is a JSON array. Unlike single
   values it keeps `true`, `null`, long integers and nested values as they are.
2. Asks with `json_type` which keys are missing, because the array shows `null` for both.
3. Returns a read-only mapping. A fetched key behaves as in the document; any other key raises
   `NotSelected`, also through `get()` and `in`.

## Usage

```python
import sqlite3

from velopt.database import NotSelected, select_json_keys

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, body TEXT)")
connection.execute("""INSERT INTO documents (body) VALUES
    ('{"title": "one", "state": null, "parts": [1, 2, 3]}'), ('{"title": "two"}')""")

for key, document in select_json_keys(connection, "documents", "body", ["title", "state"]):
    print(key, document["title"], "state" in document, document.get("state", "default"))
try:
    document["parts"]
except NotSelected as error:
    print(error)
connection.close()
```

## Benchmark

```bash
velopt bench database.project_keys --quick
```

Two keys from structured documents. `characters_fetched` is how much text the driver receives.

## Time complexity

O(total document size) for both, since JSON text has to be scanned. The database does not build
Python objects for what it skips.

## Space complexity

O(selected values) in Python, against O(document) for each row while it is parsed.

## Trade-offs

- **Small documents, or documents that are one long string, gain little or nothing.** Python's own
  parser handles those about as fast as the database, which here parses for the extraction and
  checks for missing keys.
- When most keys are needed, fetch the document.
- A key that every list shows may deserve a column of its own, or a generated column with an index.
- With a database server the gain is larger, because the documents also cross the network.

## Limitations

- Keys at the top level only; 1 to 60 of them; printable ASCII without `"` and `\`. Others raise
  `ValueError`: JSON may hold them as escapes that older SQLite versions do not match.
- A document that is no object has none of the keys. A NULL document gives `None`. Invalid JSON
  raises `sqlite3.OperationalError`; the baseline raises `json.JSONDecodeError`.
- If a document repeats a key, SQLite takes the first and Python's parser the last.
- The column must hold text, not a BLOB. SQLite must have its JSON functions, which are built in
  since 3.38 and were common before.
- `where` becomes part of the SQL: write it in the program and pass values in `parameters`.
- Other databases: PostgreSQL has `->` for one key and `jsonb_build_object` for several, and keeps
  long values apart, compressed, so each access may unpack the document once more.

## Tests

`tests/database/project_keys` compares with the parsed document for all JSON types, missing keys
against `null`, NULL and non-object documents, odd but allowed key names, 1 to 60 keys, and checks
that an unlisted key raises through `[]`, `get` and `in`.
