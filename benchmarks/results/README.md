# Stored results

Each folder is one run of `benchmarks/runner/run_all.py`: a JSON file for every technique and a
`SUMMARY.md` made from them. [docs/benchmarking.md](../../docs/benchmarking.md) explains the columns.

## linux-x86_64-python3.12

[Summary](linux-x86_64-python3.12/SUMMARY.md)

- All 531 techniques, with `--services --isolate`, 5 mirrored rounds, no other measurement running.
- A Linux container on a desktop computer. It could use the time of 10 processors and 6 GB of
  memory; the files name all 20 logical processors that the system shows.
- NumPy 2.5.5, Pillow 13.0.0, pypdfium2 5.16.1, psycopg 3.3.11, and the compiled extension.
- PostgreSQL 18.7 ran in a second container on the same computer with its default settings, so
  client and server shared the processors and the network cost almost nothing.

What came out, counted by the fastest variant beside the reference on the last data set of each
technique, with 5 % as the border:

| | Techniques |
|---|---:|
| the point is not time; read the observed facts | 307 |
| faster | 204 |
| about the same | 11 |
| slower | 9 |

The last data set is often the least favourable one on purpose, for example text without any numbers
for a parser that skips numbers. The notes in each JSON file say what it stands for.
