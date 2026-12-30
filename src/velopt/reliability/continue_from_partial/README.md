# Continue from a partial output

`reliability.continue_from_partial`

## Problem

A long output is generated piece by piece: a text, a transcript, a report. The connection breaks
when most of it has arrived. The usual retry throws that part away and pays for it again, and may be
interrupted again.

## When to use it

- Producing the output is slow or costs money for each piece.
- The producer accepts the beginning of an output and writes only what follows.
- Interruptions happen now and then, or the length of one answer is limited.

To stop a preparation phase on purpose and continue behind it, see
`reliability.closed_preparation`.

## Approach

Hand the text that has arrived back to the producer as the beginning and ask for the rest. Join the
parts, remove what is repeated at the joint, and add up the usage. Do this a limited number of
times. If the output is still unfinished, return it with a mark that says so.

## Baseline implementation

[baseline.py](baseline.py) calls the producer from the beginning until one call gets through.

## Optimized implementation

[optimized.py](optimized.py):

1. `continue_output` calls the producer with an empty beginning. While the part that comes back is
   not finished, it calls again with all the text so far, at most `max_continuations` times.
2. With `can_continue=False` it makes one call only. A producer that ignores the beginning would
   start a second output, and joining the two would give nonsense.
3. `joint_overlap` looks for the longest repetition at a joint, between `shortest_overlap` and
   `longest_overlap` characters. A shorter one may be a coincidence and is kept.
4. The usage of every part is added up, also for text that was removed.
5. An error in a continuation does not lose the text. It ends the attempts and is returned with it.

## Usage

```python
from velopt.reliability import OutputPart, continue_output

SONG = "ten green bottles hanging on the wall, and if one green bottle should fall"


def sing(beginning: str) -> OutputPart:
    """Stands for a slow producer that manages 40 characters before it is cut off."""
    rest = SONG[len(beginning) :]
    return OutputPart(rest[:40], finished=len(rest) <= 40, usage={"seconds": len(rest[:40]) / 10})


result = continue_output(sing, can_continue=True)
if result.complete:
    print(result.text, result.parts, result.usage)
else:
    print("only a part arrived:", result.text, result.error)
```

Run the example with `velopt demo reliability.continue_from_partial`.

## Benchmark

```bash
velopt bench reliability.continue_from_partial --quick
```

A producer does a fixed amount of work per word and is interrupted zero to three times per output.
Both variants meet the same interruptions and must deliver the same complete texts.
`words_produced` counts the work that was done, with everything thrown away or repeated.

## Time complexity

The producer writes n characters plus the repetitions. Each joint compares O(k) candidates for a
limit of k characters, most of which differ in the first character.

## Space complexity

O(n): the text is held once, and copied when a part is added.

## Trade-offs

- If interruptions are rare or outputs short, starting over is simpler and costs little.
- Many producers charge for reading the beginning too. A continuation is then cheaper, not free.
- The joint can be visible: a continued text may differ from one that was written in one go. For
  output that must be consistent as a whole, such as program code, check the result.

## Limitations

- **Whether the producer really continues is your statement.** `can_continue=True` for one that
  starts again gives a wrong text that is marked as complete.
- A repetition shorter than `shortest_overlap` stays in the text. A longer one that was meant to be
  there, such as a ruler of dashes or a refrain, is removed. Set both limits to suit your text.
- Always look at `complete`. An incomplete result carries its text, but it is not the output.
- An exception of the first call is passed on. The usage of a call that raises is not known; let
  the producer catch its interruption and return an `OutputPart` instead.
- The calls are synchronous. In a coroutine run the function through `asyncio.to_thread`.
- No state is kept: if the process dies, the parts are gone.

## Tests

`tests/reliability/continue_from_partial` cuts an output at random places, with and without
repetition at the joints, compares the overlap with a slow search, and covers producers that cannot
continue, deliver nothing, fail at the start or later, or are cancelled.
