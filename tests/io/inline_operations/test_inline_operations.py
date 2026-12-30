import asyncio
import random
from contextlib import aclosing
from fractions import Fraction

import pytest

from velopt.io.inline_operations import InlineOperations, NotComputable, arithmetic, baseline


def pieces(chunks, log=None, name="first"):
    async def produce():
        try:
            for chunk in chunks:
                yield chunk
        finally:
            if log is not None:
                log.append(f"closed {name}")

    return produce


async def collect(relay, produce, resume=None):
    async with aclosing(relay.stream(produce, resume)) as stream:
        return [piece async for piece in stream]


def relayed(chunks, **options):
    relay = InlineOperations(**options)
    return "".join(asyncio.run(collect(relay, pieces(chunks)))), relay


TEXTS = {
    "a {{=1+2}} b": "a 3 b",
    "{{=6*7}}": "42",
    "{ {{ {{x}} {{=2}}{": "{ {{ {{x}} 2{",
    "{{{=1}}}": "{1}",
    "x {{=1/0}} y {{=1+}} z": "x [not computable] y [not computable] z",
    "open {{=1+2": "open {{=1+2",
    "open {{=1+2}": "open {{=1+2}",
    "half {{": "half {{",
    "n={{=12}}5": "n=12 5",
    "n={{=12}}.5 and {{=12}}. End {{=3}},": "n=12 .5 and 12. End 3,",
    "1{{=2+3}} 1.{{=2}} {{=1}}{{=2}} {{=4}}.{{=5}}": "1 5 1. 2 1 2 4 .5",
    "{{=123456789+1}} {{=0000}}": "123456790 0",
}


@pytest.mark.parametrize("text", TEXTS)
def test_every_cut_in_two_and_three_gives_the_same_text(text):
    expected = TEXTS[text]

    async def cut(chunks):
        return "".join(await collect(InlineOperations(), pieces(chunks)))

    async def body():
        assert await cut([text]) == expected
        assert await cut(list(text)) == expected
        for one in range(len(text) + 1):
            for two in range(one, len(text) + 1):
                assert await cut([text[:one], text[one:two], text[two:]]) == expected

    asyncio.run(body())


def reference(text, limit):
    out, place = [], 0
    while place < len(text):
        if text.startswith("<<", place):
            end = text.find(">>", place + 2)
            if end >= 0 and end - place - 2 <= limit:
                out.append("V")
                place = end + 2
                continue
        out.append(text[place])
        place += 1
    return "".join(out)


def test_random_texts_and_cuts_match_a_replacement_in_the_whole_text():
    pick = random.Random(7)
    for _ in range(600):
        text = "".join(pick.choice(["<", ">", "<<", ">>", "a", "b"]) for _ in range(14))
        cuts = sorted(pick.sample(range(len(text) + 1), 4))
        chunks = [text[a:b] for a, b in zip([0, *cuts], [*cuts, len(text)], strict=True)]
        got = relayed(chunks, opening="<<", closing=">>", limit=4, evaluate=lambda _: "V")[0]
        assert got == reference(text, 4), chunks


def test_nothing_of_a_marker_is_released_before_it_is_decided():
    text = "ab {{=11*11}} cd {{=2}}"
    passed = asyncio.run(collect(InlineOperations(), pieces(list(text))))
    assert all("{" not in piece and "=" not in piece and "*" not in piece for piece in passed)
    assert passed[:3] == ["a", "b", " "]


def test_the_limit_says_how_long_a_marker_may_be():
    assert relayed(["{{=1+1}}"], limit=3)[0] == "2"
    text, relay = relayed(list("{{=1+11}} {{=2}}"), limit=3)
    assert text == "{{=1+11}} 2" and relay.usage.unclosed == 1
    seen = []

    async def endless():
        yield "{{="
        for number in range(50):
            seen.append(number)
            yield "1"

    async def first():
        async with aclosing(InlineOperations(limit=10).stream(endless)) as stream:
            return await anext(stream)

    assert asyncio.run(first()).startswith("{") and len(seen) <= 12


def test_an_evaluator_that_fails_or_misbehaves_gives_the_plain_text():
    def broken(_):
        raise RecursionError

    for evaluate in (broken, lambda _: 5, lambda _: "{{=1}}"):
        text, relay = relayed(["<{{=1}}>"], evaluate=evaluate, unable="?")
        assert text == "<?>" and relay.usage.failed == 1 and relay.usage.computed == 0


def test_the_arithmetic_is_exact():
    assert arithmetic("0.1+0.2") == "0.3"
    assert arithmetic(" -(2 + 3) * 4 ") == "-20"
    assert arithmetic("1/3") == "1/3"
    assert arithmetic("-1/8") == "-0.125"
    pick = random.Random(3)
    for _ in range(300):
        a, b, c = (pick.randint(1, 999) for _ in range(3))
        assert Fraction(arithmetic(f"{a}/{b}-{c}*.5")) == Fraction(a, b) - Fraction(c, 2)


@pytest.mark.parametrize(
    "expression",
    [
        "", "2**10", "7//2", "1%2", "__import__('os')", "a+1", "1e999999", "0x10", "1_000",
        "1j", "(1).real", "1,2", "()", "007", "1/(2-2)", "9" * 201, "-" * 100 + "1",
        "1+" * 50 + "1", "*".join(["9" * 30] * 6),
    ],
)  # fmt: skip
def test_the_arithmetic_refuses_the_rest(expression):
    with pytest.raises(NotComputable):
        arithmetic(expression)


def test_continuations_go_on_from_the_value_and_close_the_old_producer_first():
    log, asked = [], []

    def resume(text, results):
        asked.append((text, [result.value for result in results]))
        log.append("start")
        if len(results) == 1:
            return pieces(["5 apples, then {{=", "1+1}} guessed"], log, "second")()
        return pieces([" pears."], log, "third")()

    relay = InlineOperations()
    first = pieces(["I have {{=2*6}} which I guess", "more"], log)
    text = "".join(asyncio.run(collect(relay, first, resume)))
    assert text == "I have 12 5 apples, then 2 pears."
    assert asked == [("I have 12", ["12"]), ("I have 12 5 apples, then 2", ["12", "2"])]
    assert log == ["closed first", "start", "closed second", "start", "closed third"]
    assert relay.usage.runs == 3


def test_continuations_are_capped_and_failed_values_do_not_continue():
    def resume(_, results):
        return pieces([" {{=2}} {{=3}} end"])()

    relay = InlineOperations(continuations=1)
    text = "".join(asyncio.run(collect(relay, pieces(["{{=x}} {{=1}} lost"]), resume)))
    assert text == "[not computable] 1 2 3 end"
    assert relay.usage.runs == 2


def test_errors_and_early_closing_close_the_producer():
    log = []

    async def failing():
        try:
            yield "abc {{"
            raise OSError("broke")
        finally:
            log.append("closed")

    with pytest.raises(OSError):
        asyncio.run(collect(InlineOperations(), failing))
    assert log == ["closed"]

    async def stop_early():
        relay = InlineOperations()
        async with aclosing(relay.stream(pieces(["one", "two"], log, "one"))) as stream:
            await anext(stream)
        assert log[-1] == "closed one"
        with pytest.raises(RuntimeError):
            await anext(relay.stream(pieces([])))

    asyncio.run(stop_early())


def test_cancellation_during_a_continuation_closes_it():
    log = []

    async def body():
        async def hanging(_, __):
            try:
                yield " and"
                await asyncio.Event().wait()
            finally:
                log.append("closed second")

        task = asyncio.create_task(collect(InlineOperations(), pieces(["{{=1}}"], log), hanging))
        for _ in range(10):
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)

    asyncio.run(body())
    assert log == ["closed first", "closed second"]


def test_wrong_settings_are_refused():
    for options in ({"opening": ""}, {"limit": -1}, {"continuations": -1}, {"unable": "{{="}):
        with pytest.raises(ValueError):
            InlineOperations(**options)


def test_the_baseline_runs_twice_only_when_something_is_asked():
    async def main(first):
        return await baseline.with_tool_step(
            pieces([first]), lambda text: ["6*7"] if "?" in text else [], answer, arithmetic
        )

    async def answer(values):
        yield f"it is {values[0]}"

    assert asyncio.run(main("?")) == baseline.ToolStep("it is 42", 2)
    assert asyncio.run(main("no sum")) == baseline.ToolStep("no sum", 1)
