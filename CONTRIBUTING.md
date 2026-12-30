# Contributing

## Set up

```bash
git clone https://github.com/BARD48/optimization
cd optimization
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install --upgrade "pip>=25.1"
python -m pip install -e ".[all]" --group dev
```

Python 3.11 or later. Rust is needed only for the compiled extension; see
[docs/native-extension.md](docs/native-extension.md).

## Checks

```bash
python -m pytest -m "not slow and not postgres"   # quick
python -m pytest -m slow                           # long ones
ruff check . && ruff format --check .
mypy
velopt check                                       # catalog, documents, examples
python scripts/render_catalog.py                   # after a change in catalog.toml
```

Tests that need a real PostgreSQL server start one in a throwaway container:

```bash
python scripts/postgres.py up                      # prints the VELOPT_TEST_DSN to set
python -m pytest -m postgres
python scripts/postgres.py down                    # removes the container and its data
```

## Adding a technique

A technique is one idea that can be changed on its own. Two settings that can be turned
independently are two techniques. Its id is `<domain>.<name>`, and everything else follows from it:

| File | Content |
|---|---|
| `src/velopt/<domain>/<name>/baseline.py` | the usual way, written honestly |
| `src/velopt/<domain>/<name>/optimized.py` | the solution; imports nothing from Velopt, so that it can be copied |
| `src/velopt/<domain>/<name>/example.py` | `main()` that shows it in a second or two, offline |
| `src/velopt/<domain>/<name>/benchmark.py` | a `SUITE`: variants, generated data, and what "the same answer" means |
| `src/velopt/<domain>/<name>/README.md` | the twelve sections `velopt check` asks for |
| `tests/<domain>/<name>/` | proof of the contract: equality, limits, errors, cancellation, leaks |
| `catalog.toml` | the registration; `CATALOG.md` is generated from it |

Rules that keep the library trustworthy:

- **Correct before fast.** The benchmark refuses to time a variant whose answer differs.
- **Count, do not time, in tests.** Assert calls, bytes, rows or comparisons. Speed is never a
  condition of a test or of CI.
- **No numbers in documents**, except in files a benchmark run wrote.
- **Say when it does not pay.** Every README has trade-offs; an idea that brought nothing goes to
  `experiments/` with its outcome, code and tests.
- **An unsafe shortcut is not an option of the API.** Show it in a bounded regression test and ship
  the safe solution.
- **Data is made by code.** No real documents, no recorded traffic, no calls to live services.
- Tests bind to `127.0.0.1` on a free port, use injected clocks instead of sleeping, and put a limit
  on everything that could wait for ever.

## Before publishing anything

`python scripts/audit_release.py` looks for secrets, personal paths and machine names in what git
would publish; `--history` adds the local commits, and `dist/*` can be given to look into built
packages. `python scripts/check_package.py` builds the packages and uses them in an empty
environment.

By contributing you agree that your work is published under the [MIT License](LICENSE).
