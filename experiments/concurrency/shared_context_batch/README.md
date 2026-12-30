# Shared context batch

`concurrency.shared_context_batch`

**An experiment:** correct, but not recommended in general. See Trade-offs.

## Problem

Many small questions are asked about one long text: does it mention a price, which language is it,
is there a date. Each question goes out in a call of its own, and each call carries the whole text.
Nearly everything that is sent, and paid for, is the same text again and again.

## When to use it

- The context is much longer than the questions and answers, and it does not change between them.
- The service cannot keep the context from one call to the next.
- The questions have nothing to do with each other, and a slightly different answer does no harm.

## Approach

Put several questions behind one copy of the context. Give each an identifier, ask for it back with
the answer, and trust nothing that does not match.

## Baseline implementation

[baseline.py](baseline.py) sends each question on its own, several at a time.

## Optimized implementation

[optimized.py](optimized.py):

1. The questions are divided into groups of at most `group`, numbered within their group.
2. An answer counts if its identifier belongs to the group and came exactly once.
3. Questions whose answer is missing or came twice are asked again, each on its own. Answers with
   an unknown identifier are ignored.
4. If the call of a group fails, each of its questions is asked on its own. So one failure, or one
   question that the service cannot stand, costs the others nothing but time.
5. Nothing is asked more than twice. What fails then has its error in its `Reply`.

## Usage

```python
import asyncio

from experiments.concurrency.shared_context_batch import ask_together


async def ask(context, questions):  # one call to your service
    return [(name, f"{question} -> {len(context)}") for name, question in questions.items()]


async def main():
    replies = await ask_together("a long text", ["one?", "two?", "three?"], ask, group=2)
    for reply in replies:
        print(reply.answer, "in a group" if reply.together else "alone")


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.shared_context_batch --quick
```

A simulated service that now and then loses an answer, doubles one, or fails for a whole group. The
answers are the same in all variants, because this service answers each question for itself.
`bytes_sent` shows the gain, `questions_sent` how many were asked twice.

## Time complexity

O(questions). Between `questions / group` calls and that number plus one for each question.

## Space complexity

O(questions and answers). The context is held once.

## Trade-offs

Why this is not recommended in general:

- **Answers can influence each other.** A model that sees ten questions at once does not answer each
  as if it stood alone, and nothing in the result shows it. This code can check identifiers, not
  the content; an answer under the wrong identifier is not noticed.
- **Errors are shared.** One bad question can spoil the call for its whole group. They are then
  asked again one by one, which costs more than if they had been from the start. If the service is
  down, every question adds a call.
- A group is as slow as all its answers together, so the first answer comes later.
- If the service can keep a context, by a cache for repeated beginnings or by a reference to an
  upload, use that. It saves the same bytes and keeps the questions apart.
- It does save bytes. For questions whose answers can be checked by other means, that may be enough.

## Limitations

- One more question can be added to a call that is made anyway. Whoever waits for its answer must
  then be released when that call never happens. `ask_together` does not do this.
- The caller builds the message and reads the answer: `ask` must return pairs of identifier and
  answer. Identifiers are texts from "1" to the size of the group.
- The size of a group is limited by number, not by length.
- Errors do not raise, they are in `Reply.error`. A cancellation ends all calls and is raised.
- `ValueError` for a `group` or `in_flight` below 1.
- For one event loop. It is not thread-safe.

## Tests

`tests/experiments/concurrency/shared_context_batch` covers order, missing, doubled and unknown
identifiers, malformed answers, failing groups and questions, both limits, cancellation, and random
behaviour of the service.
