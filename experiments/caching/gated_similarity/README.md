# Similar questions behind rules and a judge

`caching.gated_similarity`

**An experiment, not recommended for general use.** A wrong hit is a wrong answer.

## Problem

People ask the same thing in different words. A cache keyed by the text of the question misses
each new wording, although the expensive answer is there. Caches that reuse the answer of the most
**similar** question hit more often, but similar texts can mean opposite things.

## When to use it

- Answers are very expensive, the same questions come in many wordings, and a careful judge is
  available that is much cheaper than an answer.
- A wrong answer now and then can be tolerated and corrected.
- Otherwise use the exact question as the key.

## Approach

Let similarity find a candidate and nothing more. Refuse it by hard rules, then ask a judge.
Whatever is not clearly the same is a miss.

## Baseline implementation

[baseline.py](baseline.py) reuses an answer for the same question only, apart from case, spacing
and marks at the end.

## Optimized implementation

[optimized.py](optimized.py):

1. The normalised question is looked up. If it is known, its answer is returned.
2. Otherwise known questions are compared by the three-letter pieces they share. Only those whose
   hard facts are equal are considered: numbers and number words in the same order, the same
   symbols, as many negations, and the same side of each pair of opposite words.
3. The nearest one above the threshold is shown to `judge(new, known)`, once. Only `True` counts.
4. Without a judge, or if it raises, the result is a miss. There is no way to switch the rules off
   and reuse by similarity alone.

## Usage

```python
from experiments.caching.gated_similarity import GatedAnswers


def judge(new, known):
    """Ask a model or a person here. This one accepts a change of one small word."""
    return len(set(new.split()) ^ set(known.split())) <= 2


answers = GatedAnswers(judge, threshold=0.6)
answers.set("How do I enable the alarm?", "press the green button")
assert answers.get("How can I enable the alarm?") == "press the green button"
assert answers.get("How do I disable the alarm?") is None  # the judge is not even asked
print(answers.stats())
```

## Benchmark

```bash
velopt bench caching.gated_similarity --quick
```

Questions about devices in two wordings each, with opposites and numbers among them. All answers
must be equal. Time, the answers computed (`computed`) and the decisions of the judge (`judged`)
are compared.

## Time complexity

O(n) per question that is not known literally, for n entries: all are looked through. O(1) for one
that is.

## Space complexity

At most `max_entries` answers, each with its question and the set of its pieces.

## Trade-offs

- **Why it is not recommended.** Every similar hit costs a call of the judge, and every new
  question is compared with all known ones. If the judge is good enough to trust, it usually costs
  a large part of an answer; if it is cheap, it makes mistakes, and each one is a wrong answer
  that looks right. The benchmark has a judge that never errs, which no real one is.
- The rules refuse much that would have been right, such as "2" and "two". That is intended.
- More hits can often be had without risk: normalise the question, or let users choose from known
  ones.

## Limitations

- The rules know numbers, symbols and listed words. They do not know names: "the weather in Paris"
  and "the weather in Rome" pass them. Only the judge stands between them and a wrong answer.
- The word lists are English and short. Pass `negations`, `opposites` and `number_words` for your
  language and subject.
- Keep one object per scope (tenant, permissions, settings), and forget answers when their sources
  change; there is no expiry.
- Errors of the judge count as "no" and are not reported.
- `ValueError` for a threshold outside of 0 to 1 and for `max_entries` below 1.
- Thread-safe. The judge runs in the calling thread, outside the lock.

## Tests

`tests/experiments/caching/gated_similarity` first shows that similarity alone would confuse
opposites, numbers and negations, being nearer than a harmless rewording. Then it checks that none
of them passes, even with a judge that always says yes, and covers judges that refuse or fail,
eviction and other languages.
