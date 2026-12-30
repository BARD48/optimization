# Only the open block again

`documents.incremental_blocks`

## Problem

A text arrives piece by piece, from a generator or an editor, and is checked after each piece. If
every check begins at the first character, the total work grows with the square of the length.

## When to use it

- Text that only grows at its end, checked many times on the way.
- Checks that look at one paragraph or one code block at a time: forbidden words, broken markup,
  repeated sentences, language.

## Approach

A paragraph followed by a blank line is finished, and so is a fenced code block after its closing
fence. Nothing that comes later can change them, so their verdicts stay. Only the block at the end
is still open and is checked again.

## Baseline implementation

[baseline.py](baseline.py) divides the whole text into blocks and checks all of them at every step.

## Optimized implementation

[optimized.py](optimized.py): `BlockChecker` remembers how far it has read, whether it is inside a
fence, where the open block begins, and the verdicts of the closed ones. `update` receives the
whole text so far, reads the new complete lines, closes what they close, and checks the rest. If
the new text does not begin with the old one, it starts anew.

## Usage

```python
from velopt.documents import BlockChecker

checker = BlockChecker(lambda block: "secret" not in block)
text = ""
for piece in ("First para", "graph.\n", "\nNow a sec", "ret one.\n", "\nThe end."):
    text += piece
    verdicts = checker.update(text)
print(verdicts, checker.checked_characters, "characters checked")
```

## Benchmark

```bash
velopt bench documents.incremental_blocks --quick
```

A text of paragraphs and code blocks grows by a few characters at a time. The verdicts after every
piece must be the same in both variants. The characters handed to the check are reported.

## Time complexity

For n characters in s steps, with open blocks of at most b characters: O(n + s × b) checked
characters instead of O(n × s). Beyond that, each step compares the old text with the new one, a
plain comparison of memory, and copies the list of verdicts.

## Space complexity

One verdict per block and a reference to the last text.

## Trade-offs

- **A renderer should keep all but the last two blocks.** A finished block can still be read
  differently once the next line arrives: in full Markdown a line of a paragraph becomes a heading
  or a table header by the line after it. Verdicts of the blocks as cut here are not affected, but
  what is drawn from them may be.
- **One endless block brings the old cost back**: a code block that is never closed is checked from
  its first line at every step.
- For short texts, or a few steps, checking everything is simpler and as good.
- Check less often, for example once per line, if the verdict is not needed after every piece.

## Limitations

- The check may only depend on its block. Rules that reach across blocks (numbering, a word used
  twice in the document) do not fit.
- The rules are a small part of Markdown: blank lines and fences. Lists, quotes and HTML blocks are
  treated as paragraphs.
- A last line without its line end does not divide blocks yet.
- An error in the check is raised; the next `update` checks the same block again.
- One checker belongs to one text and one thread.

## Tests

`tests/documents/incremental_blocks` compares the verdicts with the baseline after every single
character of random and hand-made texts (fences of different lengths, tildes, Windows line ends,
blank lines in code), counts the characters checked, and covers replaced texts, repeated calls and
a check that fails.
