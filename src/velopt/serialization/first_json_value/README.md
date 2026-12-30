# The first JSON value in a text

`serialization.first_json_value`

## Problem

A program or a language model answers with prose around the data: a sentence, a code fence, the JSON
object, another sentence. The usual search tries `json.loads` on every slice from an opening to a closing
bracket. That is slow, and if the answer was cut off, it returns a complete piece from inside the
broken value as if it were the answer.

## When to use it

- The data comes with text around it, and you cannot change the sender.
- A truncated answer must be noticed, not repaired.

## Approach

At a bracket that can open a value, let the JSON decoder read. It knows strings and escapes, stops at the
matching bracket and decodes on the way, so one pass does everything. When it fails, the place of the
error tells whether the bracket was prose or the text ended too early.

## Baseline implementation

[baseline.py](baseline.py) tries every slice between an opening and a closing bracket, shortest first.

## Optimized implementation

[optimized.py](optimized.py):

1. A regular expression finds a bracket followed by something that may stand there in JSON. `{name}` and
   `[the list]` are passed over without a try.
2. `raw_decode` reads one value from that place and ignores what comes after it.
3. If it fails, and everything up to the end of the text was valid JSON, the value is truncated:
   `TruncatedJson`. Otherwise the search goes on behind the bracket.

## Usage

```python
from velopt.serialization import JsonSearchError, TruncatedJson, first_json_value

answer = 'Sure {as asked}: {"text": "a } b", "ids": [1, 2]} Anything else?'
assert first_json_value(answer) == {"text": "a } b", "ids": [1, 2]}

try:
    first_json_value('Here it is: {"ids": [1, 2], "te')
except TruncatedJson as error:
    print(error)

try:
    first_json_value('{"id": 1, "id": 2}', unique_names=True)
except JsonSearchError as error:
    print(error)
```

Run the example with `velopt demo serialization.first_json_value`.

## Benchmark

```bash
velopt bench serialization.first_json_value --quick
```

The answers have brackets in the prose and inside strings. The decoded values are compared. All of them are
complete, because on truncated ones the two ways differ on purpose.

## Time complexity

O(n) for ordinary text: brackets that open no value fail after a few characters. Trying slices is
O(n × b) for b closing brackets, and more if the prose has brackets too.

## Space complexity

The decoded value. The baseline also copies each slice it tries.

## Trade-offs

- If the sender can answer with JSON alone, ask for that and use `json.loads`.
- A cut-off value is refused whole. For a long list of independent members, rescuing the complete
  ones can be better, if the caller marks the result as partial; this does not do it.
- If the first bracket is known to open the value, `json.JSONDecoder().raw_decode` does the same job.

## Limitations

- Any text that is valid JSON counts, also a footnote like `[1]` in front of the data.
- Invalid JSON is not repaired: a value with a trailing comma, single quotes or a raw line break in a string
  is not found, but a valid piece inside it may be.
- Only objects and arrays are found.
- All errors are `ValueError`s. `TruncatedJson` is a `JsonSearchError`.
- No state is shared, so threads can use it at the same time. It does not wait.

## Tests

`tests/serialization/first_json_value` puts random values into prose with brackets, cuts them at every
position and expects `TruncatedJson` each time, and covers brackets and escapes in strings, repeated names,
values that are nested too deeply, and text made to be slow.
