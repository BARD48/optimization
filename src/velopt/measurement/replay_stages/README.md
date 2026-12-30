# Replay recorded stages

`measurement.replay_stages`

## Problem

A pipeline searches, then ranks. To choose a setting of the ranking, the whole pipeline runs once
per setting. That is slow and costs money for remote calls. And because the search does not return
exactly the same twice, two settings are compared on different inputs.

## When to use it

- Several variants of a late stage are compared, and the stages before it are slow, costly or not
  repeatable.
- The outputs of the early stages can be written as JSON.
- Results have to be scored again later, with a better scorer.

## Approach

Record the outputs of the early stages once, under a key made from the stage, its version and its
inputs. Run every variant of the late stage on the recording. Store raw outputs and compute scores
from them when needed.

## Baseline implementation

[baseline.py](baseline.py) runs the whole pipeline for each variant.

## Optimized implementation

[optimized.py](optimized.py), the class `StageRecorder`:

1. The key is a digest of stage name, version and all inputs in one fixed JSON form.
2. If a recording with that key exists, its outputs are returned and nothing is computed.
3. Otherwise they are computed and written to a temporary file, which is renamed when complete.
4. The last line holds the number of outputs and a digest. A file without it, or with another one,
   counts as `damaged` and is made again.
5. Chains work by themselves: the outputs of one stage are the inputs of the next, so a change early
   on changes all keys behind it.

## Usage

```python
import tempfile

from velopt.measurement import StageRecorder


def search(question):  # slow and costly in real life
    return [{"id": n, "score": len(question) / (n + 1)} for n in range(5)]


with tempfile.TemporaryDirectory() as folder:
    recorder = StageRecorder(folder)
    for cut in (2, 4, 8):
        found = recorder.outputs("search", "v1", ["short", "a longer one"], search)
        print(cut, [sum(hit["score"] >= cut for hit in hits) for hits in found])
    print("searches made:", recorder.computed, "- replayed:", recorder.replayed)
```

## Benchmark

```bash
velopt bench measurement.replay_stages --quick
```

Several settings of a final step behind a costly made-up search. Both ways must choose the same
results; `searches` counts how often the early stage ran.

## Time complexity

One run of the early stages, plus O(bytes) of reading and hashing for each variant.

## Space complexity

O(outputs) on disk for each content key, and in memory while one is used.

## Trade-offs

- With a single variant the recording only costs. It pays from the second one on.
- A setting that is best on one recording may be best for its noise. Confirm the winner with a full
  run on fresh inputs.
- The late stage is judged as if the early ones were free. Judge the time of the whole pipeline
  separately.

## Limitations

- **`version` must change with the code and settings of the stage.** Nothing can notice a change
  that is not in the key.
- Outputs must be JSON values: no `nan`, no bytes, keys become text, tuples become lists. This is
  the same in the first run and in replays.
- Recordings contain the data that went through the pipeline. Treat the folder accordingly.
- Old recordings are not deleted.
- If `compute` raises, nothing is recorded, not even the outputs before the error.
- One recorder per thread. Processes may share a folder. On Windows, replacing a file that another
  process is reading at that moment raises `PermissionError`.

## Tests

`tests/measurement/replay_stages` covers new keys for changed inputs, versions and earlier stages,
cut and altered files, errors, equal bytes for equal content, empty inputs and refused values.
