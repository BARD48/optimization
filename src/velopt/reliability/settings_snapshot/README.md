# Settings as versioned snapshots

`reliability.settings_snapshot`

## Problem

Settings can change while the program runs. If every use reads the store, each request costs
several reads, and a change between two of them gives a combination that nobody ever configured. If
a shared dictionary is updated in place, readers meet the same half-finished state. And a typing
error in the store breaks all requests at once.

## When to use it

- Settings are kept in a database or a file and may change without a restart.
- Several settings belong together, such as a host with its port or a model with its limits.
- They are read far more often than they change.

## Approach

Load all settings together, check them, freeze them, and make them current with one assignment. A
request takes the current version once and keeps it. The store is read when somebody announces a
change, and rarely without that, in case an announcement was lost.

## Baseline implementation

[baseline.py](baseline.py) reads the store whenever a setting is needed.

## Optimized implementation

[optimized.py](optimized.py), class `LiveSettings`:

- `current` is a `SettingsSnapshot` with `version` and `value`. Mappings in it are read-only and
  lists are tuples, so no request can change them for the others.
- `refresh()` loads and validates. If either fails, the old version stays, `last_error` holds the
  reason and `on_reject` is called. Equal settings are not a new version.
- `start()` or a `with` block runs a thread that refreshes after `notify()` and every `poll`
  seconds.

## Usage

```python
from velopt.reliability import LiveSettings

store = {"host": "a.example", "port": 80}


def validate(raw):
    if not 0 < raw["port"] < 65536:
        raise ValueError("port")
    return raw


with LiveSettings(lambda: dict(store), validate=validate, poll=30) as live:
    settings = live.current  # once at the beginning of a request
    store.update(host="b.example", port=8080)
    live.refresh()  # or live.notify(), which returns at once
    print(settings.version, settings.value["host"], settings.value["port"])
    print(live.current.version, live.current.value["host"], live.current.value["port"])
```

`validate` may return any object, for instance a frozen dataclass. Run the example with
`velopt demo reliability.settings_snapshot`.

## Benchmark

```bash
velopt bench reliability.settings_snapshot --quick
```

Requests use three settings each, which are changed between requests from time to time. Every
request must see the same values with both. Time and the number of reads of the store are reported.

## Time complexity

O(1) for `current`. A refresh is O(size of the settings).

## Space complexity

One frozen copy, plus older ones for as long as a request still holds them.

## Trade-offs

- A change takes effect with the next request after the refresh, not at once. For a permission that
  must be withdrawn immediately, ask the source.
- Without `notify`, changes are seen after up to `poll` seconds.
- If every record carries the version of the settings it was made with, figures from before and
  after a change can be compared. `version` counts within one process and starts again at 1;
  across restarts or processes, record a revision or digest that comes from the store.
- For settings that never change at run time, load them once and leave this out.

## Limitations

- `load` must return a consistent set: read all settings in one query or transaction.
- `notify` reaches this process only. How other processes learn of a change is up to you: a
  database notification, a message, a signal.
- `freeze` copies mappings, lists, tuples and sets. Objects made by `validate` stay as they are, so
  make them immutable. Read-only mappings cannot be passed to `json.dumps` or `pickle`.
- An error at the first load is raised by the constructor.
- An error raised by `on_reject` goes to the caller of `refresh`; in the thread it is logged.
- `stop` waits up to `timeout` for a `load` that hangs, then leaves the daemon thread behind.
- Thread-safe. `current` needs no lock and may be read in async code; `refresh` blocks.

## Tests

`tests/reliability/settings_snapshot` covers rejected and unreachable stores, frozen values, equal
settings, readers during many changes, announcements during a refresh, polling, and a thread that
ends.
