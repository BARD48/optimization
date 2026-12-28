# Retokenise around an edit

`indexing.local_retokenize`

## Problem

An editor, a chat box or a live index keeps the tokens of a text. One typed character makes it scan
the whole text again, although all other tokens are the same as before.

## When to use it

- A long text changes in small steps and its tokens are needed after each step.
- Further work is done per token (highlighting, looking up, embedding) and should be done only for
  the tokens that changed.
- The tokenizer is a regular expression that looks forward only.

## Approach

Text before the edit gives the same tokens as before, up to the last token whose end did not touch
the edit. Start scanning there. As soon as a new token begins at a place where an old token began,
shifted by the edit's change of length, the rest of the text is the same and so are its tokens. Stop
and reuse them.

## Baseline implementation

[baseline.py](baseline.py) runs the pattern over the whole text after each edit.

## Optimized implementation

[optimized.py](optimized.py):

1. Keeps two lists with a gap at the last edit. Tokens before the gap store their distance from the
   start of the text, tokens behind it their distance from the end. An edit in the gap changes
   neither, so nothing has to be shifted. Moving the gap costs one step per token passed.
2. Drops old tokens that began inside the replaced part.
3. Scans from the end of the last safe token until the start of a new and an old token coincide.
4. Returns a `TokenChange`: which tokens were replaced, and the new ones.

## Usage

```python
from velopt.indexing import TokenizedText

document = TokenizedText("one two four", r"\w+")
change = document.edit(8, 8, "three ")
assert document.tokens() == ["one", "two", "three", "four"]

lengths = [3, 3, 4]  # something kept per token
new = [end - start for start, end in change.added]
lengths[change.index : change.index + change.removed] = new
assert lengths == [3, 3, 5, 4]
```

## Benchmark

```bash
velopt bench indexing.local_retokenize --quick
```

A text is opened and edited forty times, mostly in one place, with a jump now and then. The
number of tokens after each edit and the final places are compared.

## Time complexity

An edit costs O(t + g): t tokens are scanned until old and new coincide, and the gap moves by g
tokens. Building the new string copies its characters, which is quick but linear. A full scan is
O(n) for the pattern as well. `spans()` and `tokens()` are O(n); use the returned change instead.

## Space complexity

O(n): two integers per token.

## Trade-offs

- For short texts a full scan takes no noticeable time and is simpler.
- If you call `spans()` after every edit, most of the gain is lost.
- Some edits have a far effect by nature. With tokens of a fixed length, one more character moves
  every border behind it, and all of the rest is scanned.

## Limitations

- **The pattern must keep the contract**, which cannot be checked for you:
  - A token depends only on the text from its first character on: no look-behind, `\b` or `^`.
  - The pattern looks at most `reach` characters past the end of the token it finds, also in
    attempts that fail. `\w+` needs 1. `\d+(\.\d+)?` needs 2, because after "12." it looks for a
    digit. A quoted string that may be left open looks to the end of the text and is not possible.
- `ValueError` is raised for places outside the text, a negative `reach` and an empty match. The
  text is then unchanged.
- Places count characters of the Python string, as slices do.
- Not safe for concurrent use: put a lock around it.

## Tests

`tests/indexing/local_retokenize` makes thousands of random edits with several patterns and compares
every state with a full scan, applies the reported changes to a list of its own, and checks how much
is scanned.
