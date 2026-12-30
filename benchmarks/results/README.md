# Stored results

Each folder is one run of `benchmarks/runner/run_all.py`: a JSON file for every technique and a
`SUMMARY.md` made from them. [docs/benchmarking.md](../../docs/benchmarking.md) explains the columns.

## linux-x86_64-python3.12

[Summary](linux-x86_64-python3.12/SUMMARY.md)

- All 582 techniques, with `--services --isolate`, 5 mirrored rounds, no other measurement running.
- A Linux container on a desktop computer. It could use the time of 10 processors and 6 GB of
  memory; the files name all 20 logical processors that the system shows.
- NumPy 2.5.5, Pillow 13.0.0, pypdfium2 5.16.1, psycopg 3.3.11, and the compiled extension.
- PostgreSQL 18.7 ran in a second container on the same computer with its default settings, so
  client and server shared the processors and the network cost almost nothing.
- Six runs under the same conditions. The first measured 531 techniques. The second measured 139
  of them again: all those where the slowest sample of a variant had taken more than 1.3 times as
  long as the fastest. The third measured the 38 techniques that were added later, once, and again
  the two whose code had changed (`indexing.repeated_block_filter`, `measurement.stand_in_service`).
  The fourth measured 26 of those 40 again, chosen by the same rule as in the second. The fifth
  measured the 13 techniques added last, once, and again the three whose compiled code had changed
  (`native.selective_json`, `native.fused_vectors`, `native.per_step_calls`). It showed that reading
  digits only in words of eight bytes makes lists of short numbers slower, so that loop was changed,
  and the sixth run measured `native.digit_runs` and the same three again. Nothing else of the fifth
  was repeated. During the sixth, idle programs used about a third of one processor. A new result
  replaced the old one in every case, whatever it was.
- The processor's clock changed during the runs. It was recorded every 5 seconds in all but the
  first. In the second and third the median was 102 % and 100 % of the nominal clock, and nine of
  ten samples lay between 74 % and 120 %, and between 71 % and 121 %. In the fourth the clock was
  lower: a median of 83 %, and nine of ten samples between 64 % and 100 %. In the fifth it was
  115 %, and between 81 % and 127 %, in the sixth 115 %, and between 87 % and 125 %.

Read ratios, not absolute times. Baseline and variants take turns in a mirrored order, so a slow
change of the clock reaches both of them, but a short one can still reach only one. In
121 techniques the slowest sample of some variant took more than 1.3 times as long as the fastest,
in 16 more than twice as long. Measuring again did not make the 26 of the fourth run steadier: all
of them still spread by more than 1.3 times. The second run moved no technique whose point is time
across the borders of the table below; the fourth moved one, `database.group_by_key`, from about
the same to faster (0.98 and 0.92 of the reference), which is inside its spread.

What came out, counted by the fastest variant beside the reference on the last data set of each
technique, with 5 % as the border:

| | Techniques |
|---|---:|
| the point is not time; read the observed facts | 345 |
| faster | 209 |
| about the same | 16 |
| slower | 12 |

The last data set is often the least favourable one on purpose, for example text without any numbers
for a parser that skips numbers. The notes in each JSON file say what it stands for.
