# Group verdict

`concurrency.group_verdict`

## Problem

A slow judge, a person, a model, a thorough check, has to decide about every member of a large
group. In many groups the answer is the same for all: all files of a folder are generated, all rows
of a source are valid. After the first hundred equal verdicts the judge goes on for thousands.

## When to use it

- The members fall into groups that are likely to be uniform in this respect.
- The judge is slow or expensive.
- A small, known share of wrong verdicts is acceptable.

## Approach

Judge a sample. If the verdicts are nearly all the same, let the others inherit that verdict. Keep
judging some of the later members, and withdraw the verdict when they contradict it.

## Baseline implementation

[baseline.py](baseline.py) judges every member once.

## Optimized implementation

[optimized.py](optimized.py):

1. The first members are judged, at least `sample` of them.
2. From their verdicts follows an upper bound for the share of members that may differ (the upper
   end of the Wilson interval, for a confidence of 95 %). The group decides only while the bound is
   at most `most_error`. A smaller `most_error` therefore needs a larger sample, whatever `sample`
   says.
3. A share `recheck` of the later members, chosen at random, is judged all the same. These verdicts
   count too: after a contradiction the bound may be too large again, and then members are judged
   until it is not.
4. `contradictions` verdicts in a row against the majority withdraw the group's verdict for good.
   `inherited` then lists the members that should be judged after all.
5. A member that was judged keeps its own verdict. Each verdict says whether it was judged or
   inherited, and why.

## Usage

```python
from velopt.concurrency import GroupVerdict


def slow_judge(name):
    return "generated" if name.endswith(".min.js") else "written"


names = [f"part{number}.min.js" for number in range(1000)]
group = GroupVerdict(sample=30, most_error=0.1, recheck=0.05)
verdicts = {name: group.decide(name, slow_judge) for name in names}
if group.withdrawn:
    verdicts |= {name: group.decide(name, slow_judge) for name in group.inherited}

print(sum(verdict.judged for verdict in verdicts.values()), "of", len(names), "were judged")
print(verdicts[names[-1]].reason)
```

With an asynchronous judge use the two halves:
`group.lookup(name) or group.record(name, await judge(name))`.

## Benchmark

```bash
velopt bench concurrency.group_verdict --quick
```

Three uniform groups, for which the verdicts must be equal, and three others: half and half, a few
that differ, and one that changes later. `wrong_elsewhere` counts the wrong verdicts in those, and
is the price for fewer `judge_calls`.

## Time complexity

O(number of different verdicts) for each member, besides the judge.

## Space complexity

O(members): the own verdicts and the list of those that inherited.

## Trade-offs

- **It makes mistakes by design.** In a group where a few members differ, most of those get the
  wrong verdict. Do not use it where a single mistake matters, or where the few are what you are
  looking for.
- For groups not much larger than the sample there is nothing to gain.
- For mixed groups it judges every member, like the baseline.
- The later a group changes, the more members have inherited a verdict that is withdrawn. Until the
  checks notice it, about `contradictions / recheck` more follow.

## Limitations

- The bound is about random samples. If the order of the members means something, such as time or
  size, shuffle them first.
- It is an approximation that is too optimistic below ten judged members; do not choose a smaller
  `sample`. It is looked at after each verdict and not just once, so the real confidence is a
  little lower than 95 %.
- The bound says how many members differ from the judge, not whether the judge is right.
- Use one object for each group. Members and verdicts must be hashable.
- An error of the judge is raised, and nothing is recorded for that member.
- `ValueError` for shares and numbers that make no sense.
- Thread-safe. The judge runs outside the lock, so two threads may judge the same member; the first
  verdict stays.

## Tests

`tests/concurrency/group_verdict` checks uniform and mixed groups, the bound against exact
probabilities, that judged members are never overruled, checks and withdrawal, errors of the judge,
and many threads.
