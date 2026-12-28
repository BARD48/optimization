# Shrink on refusal

`serialization.shrink_on_refusal`

## Problem

A receiver accepts requests up to a size, counted in units of its own: tokens, encoded bytes,
points. The sender can only estimate them. When the estimate is a little too low, the whole request
is refused, although a slightly shorter one would have been fine.

## When to use it

- The exact size is known only to the receiver, or is expensive to find out.
- The request has parts that matter less than others and may be cut.

## Approach

Send what the estimate allows. If the receiver refuses it for its size, cut the least valuable part
and send again, a few times at most. Say in the text that something was cut. Remember how wrong the
estimate was, and correct the next one.

## Baseline implementation

[baseline.py](baseline.py) sends everything once and passes a refusal on.

## Optimized implementation

[optimized.py](optimized.py):

1. If the estimates add up to less than the limit, the texts are sent as they are.
2. Otherwise texts are cut at their end, the one with the lowest `value` first, and only as far as
   needed. The beginning that remains is found by bisection and ends with a mark such as
   `[... 1200 characters left out]`, or is only `[...]` if the text was hardly longer than that.
   Every cut starts from the original text.
3. `send` raises `SizeRefused` when the receiver refuses the size. Then the next request is
   about `share` of the refused one, and `attempts` limits the number of requests.
4. `SizeRatio` keeps the correction. A refusal raises it, up to `highest`. If the receiver told its
   own count, that is used. A request that was cut and accepted at once lowers it a little, so that
   the estimate can recover.
5. Any other error is passed on at once and teaches nothing.

## Usage

```python
import math
from velopt.serialization import Passage, SizeRatio, SizeRefused, send_shrinking


def send(texts: list[str]) -> str:
    """Stands for a call over the network that translates the receiver's refusal."""
    body = "\n".join(texts).encode()
    if len(body) > 120:
        raise SizeRefused(actual=len(body))
    return f"accepted {len(body)} bytes"


ratio = SizeRatio()  # one per receiver, kept between requests
passages = [
    Passage("Translate:", value=math.inf),  # never cut
    Passage("şu çığ gibi büyüyen öykü " * 4, value=2),
    Passage("(context) " * 2, value=1),
]
result = send_shrinking(send, passages, limit=130, ratio=ratio)
print(result.answer, "attempts:", result.attempts, "characters left out:", result.left_out)
```

Run the example with `velopt demo serialization.shrink_on_refusal`.

## Benchmark

```bash
velopt bench serialization.shrink_on_refusal --quick
```

A receiver limits encoded bytes while the sender counts characters. What gets through unchanged in
both variants must get the same answer. The figures to look at are `answered` out of `requests`,
and what that takes: requests `sent` and texts `cut`.

## Time complexity

O(n log n) for a text of n characters that is cut, because each step of the bisection measures a
beginning of it. At most `attempts` requests.

## Space complexity

One copy of each text that is cut.

## Trade-offs

- Something is lost. If nothing may be missing, split the work into several requests instead, for
  example with `serialization.split_units`.
- A refused request still costs a round trip. If the exact size can be computed cheaply, do that and
  need no second attempt.
- Cutting at the end suits texts whose beginning matters most. Put the best part first.
- With a good estimate the first request nearly always fits, and this is only a safety net.

## Limitations

- Only what `send` reports as `SizeRefused` counts as a refusal for size. Translate the receiver's
  error exactly; a refusal for another reason would be repeated in vain.
- The last `SizeRefused` is raised when the attempts are used up or only parts with `math.inf`
  are left.
- `measure` should not get smaller when a text gets longer. The sizes of the parts are added up; what
  the receiver adds for separators must be covered by a lower `limit` or by the ratio.
- Texts are cut between characters, not between words. A character that is composed of several code
  points can be separated.
- A refused request must not have had an effect on the other side.
- `SizeRatio` is thread-safe. `send` is called synchronously; use `asyncio.to_thread` in a
  coroutine.

## Tests

`tests/serialization/shrink_on_refusal` checks which text is cut, by how much and with which mark,
the bound on attempts, protected parts, what is learned and how it fades, foreign errors, another
measure, and random requests.
