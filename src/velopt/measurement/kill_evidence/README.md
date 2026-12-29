# Evidence of a kill for lack of memory

`measurement.kill_evidence`

## Problem

A job failed. Was one of its processes killed because memory ran out? The exit code 137 says only
that the first process got SIGKILL, which a supervisor also sends after a deadline. If the kernel
picked a child process instead, the first process lives on and its exit code shows nothing at all.

## When to use it

- Jobs run in containers or systemd units on Linux with cgroup v2 and a memory limit.
- A failure must be sorted: more memory, or a bug?
- A load test must prove that nothing was killed, children included.

## Approach

The kernel counts the kills of every control group in the file `memory.events`. Read the counters
before and after. The difference is the answer, provided that both readings belong to the same
group.

## Baseline implementation

[baseline.py](baseline.py) takes SIGKILL as an exit code for a yes and everything else for a no.

## Optimized implementation

[optimized.py](optimized.py):

1. `KillEvidence()` reads `memory.events`, which includes the groups below, `memory.events.local`,
   which does not, and an identity of the group.
2. `verdict(exit_code)` reads them again. More kills than before: yes. The same number: no, and a
   SIGKILL came from somebody else.
3. After a restart the group is a new one and its counters start at zero. The identity shows that:
   the inode of the folder, or what you pass, such as the container's id and start time. The verdict
   is then "unknown", unless the new instance has kills of its own.
4. If a file cannot be read, on another system for example, the verdict is unknown, never "no".
5. With the exit code of the main process it also says whether that one was among the victims.

## Usage

```python
from velopt.measurement import KillEvidence

evidence = KillEvidence()  # the group of this process; or KillEvidence("/sys/fs/cgroup/jobs/42")
exit_code = 0  # run the job here
verdict = evidence.verdict(exit_code)

if verdict.killed is None:
    print("not known:", verdict.reason)
elif verdict.killed:
    print(verdict.kills, "killed, in groups below:", verdict.below, "- main:", verdict.main_killed)
```

To see it at work, provoke a kill in a container that is thrown away, never on a machine that
others use. In a folder that holds `optimized.py`:

```bash
docker run --rm --memory 64m --memory-swap 64m -v "$PWD:/lib:ro" -e PYTHONPATH=/lib \
  python:3.12-slim python -c '
import subprocess, sys
from optimized import KillEvidence
evidence = KillEvidence()
child = [sys.executable, "-c", "b = []\nwhile True: b.append(b\"x\" * 1000000)"]
print(evidence.verdict(subprocess.run(child).returncode))'
```

The kernel kills the greedy child, and the process that started it lives to tell: `killed=True`,
`kills=1`, and `main_killed=True`, because the exit code that was passed is the child's.

## Benchmark

```bash
velopt bench measurement.kill_evidence --quick
```

Groups made of files end in six ways whose truth is known. `wrong` and `unknown` count the answers.

## Time complexity

O(1): two short files and two calls of `stat` for each reading.

## Space complexity

O(1).

## Trade-offs

- If the main process is the only one, and nothing but the kernel sends SIGKILL, the exit code is
  enough.
- If each job gets a new child group, watch a parent that holds only that job: its counter
  includes the groups below and still shows their kills after a child group was made anew.
- The first reading must be taken before the job starts. Afterwards the counters tell only how many
  kills there were since the group exists.
- From outside a container, the runtime's own flag knows about the first process of an instance that
  is gone, which this cannot. Use both.
- Kills in groups that were removed or made anew can still be found, as the rise of the parent
  group minus the sum of the rises of the children that are left. The parent also counts the
  groups of others, so this is this job's number only if the parent holds nothing else.

## Limitations

- cgroup v2 on Linux only. Elsewhere every verdict is unknown.
- It says that a process of the group was killed, not which one. `main_killed` is `True` when the main
  process ended by SIGKILL and a kill was counted; both could have had different reasons.
- With several jobs in one group their kills cannot be told apart. Give each job its own group.
- With the mount option `memory_localevents` the kernel leaves the groups below out of the first
  file.
- `memory.events.local` needs Linux 5.2; without it `below` is `None`.
- Never raises for unreadable files. No lock, no thread; a `KillEvidence` can be asked from several
  threads.

## Tests

`tests/measurement/kill_evidence` works on made-up files only and never provokes a kill: parsing,
children, groups below, foreign SIGKILL, replaced groups, counters that fall, files that are
missing, damaged or change while they are read.
