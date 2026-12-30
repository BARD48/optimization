# Benchmarks

- [runner/run_all.py](runner/run_all.py) measures every technique in a process of its own, continues
  after an interruption and writes one JSON file each plus a summary.
- [datasets/export.py](datasets/export.py) writes the synthetic data sets to files, or proves with
  checksums that this machine makes the same ones.
- [results](results/README.md) holds stored runs with their conditions. `results/local/` is ignored by
  git.

How the figures come about and how to read them: [docs/benchmarking.md](../docs/benchmarking.md).
