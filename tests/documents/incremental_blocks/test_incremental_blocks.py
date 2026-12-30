import random

import pytest

from velopt.documents.incremental_blocks import BlockChecker, baseline
from velopt.documents.incremental_blocks.benchmark import document

TEXTS = [
    "",
    "one line",
    "\n\n\n",
    "a\n\nb\n\n\n\nc\n",
    "  \n \t \nindented\n   \nnext",
    "para\n```js\ncode\n\nmore\n```\nafter\n",
    "```\nnever closed\n\n\n",
    "```\n```\n```\n```\nx",
    "````\n```\ninside\n```\n````\nout\n",
    "~~~ info ` tick\n```\n~~~~~  \nout\n",
    "``` not a `fence`\nstill text\n\n```\ncode ``` here\n    ```\n   ```\ndone",
    "~~~\n```\n~~\n~~~x\n~~~\nend\n",
    "windows\r\nlines\r\n\r\n```py\r\ncode\r\n\r\n```\r\nafter\r\n",
    "``\n```\n",
    "text\n   ```\ncode\n```\n    ```\nindented code is no fence\n",
    "form\x0bfeed\x0cand\u2028separators\n\nare not lines\n",
]


def same_for_every_prefix(text, step=1):
    ours, usual = BlockChecker(lambda block: block), baseline.BlockChecker(lambda block: block)
    for end in [*range(0, len(text), step), len(text)]:
        assert ours.update(text[:end]) == usual.update(text[:end]), repr(text[:end])
    assert ours.restarts == 0
    return ours, usual


@pytest.mark.parametrize("text", TEXTS)
def test_every_prefix_gets_the_verdicts_of_a_full_check(text):
    same_for_every_prefix(text)
    assert BlockChecker(str).update(text) == baseline.split_blocks(text)


def test_random_texts_and_random_steps():
    draw = random.Random(12)
    parts = ["a", "word ", "\n", "\n\n", "```", "~~~", "`", "\r\n", "  ", "    ", "````\n", "```\n"]
    for _ in range(150):
        same_for_every_prefix("".join(draw.choices(parts, k=40)), step=draw.randint(1, 9))


def test_the_blocks_are_what_a_reader_expects():
    text = "Intro\nline two\n\n```py\na = 1\n\nb = 2\n```\nEnd"
    assert BlockChecker(str).update(text) == [
        "Intro\nline two",
        "```py\na = 1\n\nb = 2\n```",
        "End",
    ]


def test_a_closed_block_is_never_checked_again():
    asked = []
    checker = BlockChecker(lambda block: asked.append(block) or len(block))
    checker.update("first\n\nsecond\n\nthi")
    assert asked == ["first", "second", "thi"]
    asked.clear()
    assert checker.update("first\n\nsecond\n\nthird") == [5, 6, 5]
    assert asked == ["third"]
    asked.clear()
    assert checker.update("first\n\nsecond\n\nthird\n\n") == [5, 6, 5]
    assert asked == []  # the block was closed as it stood
    assert checker.update("first\n\nsecond\n\nthird\n\n") == [5, 6, 5] and asked == []


def test_the_work_does_not_grow_with_the_text_behind():
    short, _ = same_for_every_prefix(document(6), step=7)
    ours, usual = same_for_every_prefix(document(24), step=7)
    assert ours.checked_characters < 6 * short.checked_characters
    assert usual.checked_characters > 5 * ours.checked_characters


@pytest.mark.parametrize("new", ["", "another", "firs", "First\n\nsecond", "\nfirst\n\nsecond"])
def test_a_text_that_does_not_continue_the_old_one_starts_anew(new):
    checker = BlockChecker(str)
    checker.update("first\n\n```\nsecond")
    assert checker.update(new) == baseline.split_blocks(new)
    assert checker.restarts == 1
    longer = new + "\n\n```\nx\n```\nmore"
    assert checker.update(longer) == baseline.split_blocks(longer)
    assert checker.restarts == 1


def test_a_check_that_fails_is_raised_and_tried_again():
    broken = [True]

    def check(block):
        if block == "second" and broken[0]:
            raise RuntimeError("the check is unavailable")
        return block

    checker = BlockChecker(check)
    for text in ("first\n\nsecond\n\nthird", "first\n\nsecond\n\nthird, longer"):
        with pytest.raises(RuntimeError, match="unavailable"):
            checker.update(text)
    broken[0] = False
    assert checker.update("first\n\nsecond\n\nthird, longer") == [
        "first",
        "second",
        "third, longer",
    ]


def test_the_result_belongs_to_the_caller():
    checker = BlockChecker(str)
    checker.update("a\n\nb").clear()
    assert checker.update("a\n\nb") == ["a", "b"]
