import asyncio
import logging
import random

import pytest

from velopt.caching.expiring_credential import (
    CredentialError,
    Grant,
    TokenKeeper,
    TokenRefused,
    baseline,
)


class Issuer:
    """Hands out tokens. Its refresh values work once; a second use is recorded as an offence."""

    def __init__(self):
        self.now = 0.0
        self.life = 100.0
        self.fetches = 0
        self.running = 0
        self.most_running = 0
        self.valid = {}  # identity -> the refresh value that may be used next
        self.offences = 0
        self.error = None
        self.gate = asyncio.Event()
        self.gate.set()

    def clock(self):
        return self.now

    async def fetch(self, identity, refresh):
        self.fetches += 1
        number = self.fetches
        self.running += 1
        self.most_running = max(self.most_running, self.running)
        try:
            if refresh != self.valid.get(identity):
                self.offences += 1
            await self.gate.wait()
            if self.error:
                raise self.error
            self.valid[identity] = f"refresh-{number}"
            return Grant(f"secret-{number}", self.life, f"refresh-{number}")
        finally:
            self.running -= 1

    def keeper(self, **options):
        options = {"margin": 10, "retry_after": 5, **options}
        return TokenKeeper(self.fetch, clock=self.clock, **options)


async def settle():
    for _ in range(8):
        await asyncio.sleep(0)


def run(scenario):
    problems = []

    async def main():
        asyncio.get_running_loop().set_exception_handler(lambda _, c: problems.append(c))
        await asyncio.wait_for(scenario(Issuer()), 5)
        await settle()
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(main())
    assert problems == []


def test_a_token_is_kept_until_the_margin_before_its_end():
    async def scenario(issuer):
        async with issuer.keeper() as keeper:
            for now, secret in ((0, 1), (50, 1), (89.9, 1), (90, 2), (179.9, 2), (500, 3)):
                issuer.now = now
                token = await keeper.get("a")
                assert token.secret == f"secret-{secret}" and token.expires_at > now
            assert issuer.fetches == 3 and issuer.offences == 0

    run(scenario)


def test_the_life_counts_from_the_start_of_the_fetch():
    async def scenario(issuer):
        async with issuer.keeper() as keeper:
            issuer.gate.clear()
            caller = asyncio.create_task(keeper.get("a"))
            await settle()
            issuer.now = 30
            issuer.gate.set()
            assert (await caller).expires_at == 100

    run(scenario)


def test_all_callers_share_one_fetch_for_each_identity():
    async def scenario(issuer):
        async with issuer.keeper() as keeper:
            issuer.gate.clear()
            callers = [asyncio.create_task(keeper.get(n % 3)) for n in range(30)]
            await settle()
            assert issuer.fetches == 3
            issuer.gate.set()
            tokens = await asyncio.gather(*callers)
            assert len({token.secret for token in tokens}) == 3 and issuer.fetches == 3
            assert len({token.generation for token in tokens}) == 3
            assert all(tokens[n] is tokens[n % 3] for n in range(30))

    run(scenario)


def test_a_cancelled_caller_does_not_lose_the_refresh_value():
    async def scenario(issuer):
        async with issuer.keeper() as keeper:
            issuer.gate.clear()
            caller = asyncio.create_task(keeper.get("a"))
            await settle()
            caller.cancel()
            await asyncio.wait({caller})
            assert caller.cancelled() and issuer.running == 1
            issuer.gate.set()
            await settle()
            assert (await keeper.get("a")).secret == "secret-1"
            issuer.now = 95
            assert (await keeper.get("a")).secret == "secret-2"
            assert issuer.offences == 0 and issuer.fetches == 2

    run(scenario)


def test_a_failed_refresh_leaves_the_old_token_until_its_end():
    async def scenario(issuer):
        async with issuer.keeper() as keeper:
            old = await keeper.get("a")
            issuer.error, issuer.now = ConnectionError("down"), 91
            assert await keeper.get("a") is old and issuer.fetches == 2
            assert await keeper.get("a") is old and issuer.fetches == 2  # the pause
            issuer.now = 96
            assert await keeper.get("a") is old and issuer.fetches == 3
            issuer.now = 100  # its last moment has passed, pause or not
            with pytest.raises(ConnectionError, match="down"):
                await keeper.get("a")
            issuer.error = None
            assert (await keeper.get("a")).secret == "secret-5"
            assert issuer.offences == 0

    run(scenario)


def test_a_token_that_ends_while_its_refresh_runs_is_not_handed_out():
    async def scenario(issuer):
        async with issuer.keeper() as keeper:
            await keeper.get("a")
            issuer.now = 91
            issuer.gate.clear()
            callers = [asyncio.create_task(keeper.get("a")) for _ in range(4)]
            await settle()
            issuer.now, issuer.error = 101, ConnectionError("down")
            issuer.gate.set()
            results = await asyncio.gather(*callers, return_exceptions=True)
            assert results == [issuer.error] * 4 and issuer.fetches == 2

    run(scenario)


@pytest.mark.parametrize("life", [0, -5])
def test_a_token_that_is_already_dead_is_an_error(life):
    async def scenario(issuer):
        issuer.life = life
        async with issuer.keeper() as keeper:
            with pytest.raises(CredentialError, match="already expired"):
                await keeper.get("a")

    run(scenario)


def test_a_short_life_is_used_for_at_least_its_first_half():
    async def scenario(issuer):
        issuer.life = 8  # less than the margin
        async with issuer.keeper() as keeper:
            for now, fetches in ((0, 1), (3.9, 1), (4, 2), (7.9, 2), (8, 3)):
                issuer.now = now
                await keeper.get("a")
                assert issuer.fetches == fetches

    run(scenario)


def test_a_refusal_drops_only_the_token_that_was_refused():
    async def scenario(issuer):
        async with issuer.keeper() as keeper:
            first = await keeper.get("a")
            other = await keeper.get("b")
            keeper.refused("a", first)
            second = await keeper.get("a")
            assert second.generation > first.generation
            keeper.refused("a", first)  # a slow caller reports late
            keeper.refused("nobody", first)
            keeper.refused("b", first)
            assert await keeper.get("a") is second and await keeper.get("b") is other
            assert issuer.fetches == 3 and issuer.offences == 0

    run(scenario)


def test_many_refused_callers_cause_one_fetch_and_repeat_once():
    async def scenario(issuer):
        used = []

        async def use(secret):
            used.append(secret)
            await asyncio.sleep(0)
            if secret == "secret-1":
                raise TokenRefused
            return secret

        async with issuer.keeper() as keeper:
            answers = await asyncio.gather(*(keeper.call("a", use) for _ in range(20)))
            assert answers == ["secret-2"] * 20
            assert issuer.fetches == 2 and len(used) == 40

    run(scenario)


def test_a_second_refusal_reaches_the_caller():
    async def scenario(issuer):
        used = []

        async def use(secret):
            used.append(secret)
            raise TokenRefused("no rights")

        async with issuer.keeper() as keeper:
            with pytest.raises(TokenRefused, match="no rights"):
                await keeper.call("a", use)
            assert used == ["secret-1", "secret-2"] and issuer.fetches == 2

    run(scenario)


def test_other_errors_are_not_repeated():
    async def scenario(issuer):
        async def use(secret):
            raise ValueError("bad request")

        async with issuer.keeper() as keeper:
            with pytest.raises(ValueError, match="bad request"):
                await keeper.call("a", use)
            assert issuer.fetches == 1

    run(scenario)


def test_the_refused_token_is_not_the_fallback_of_a_failed_refresh():
    async def scenario(issuer):
        async with issuer.keeper() as keeper:
            keeper.refused("a", await keeper.get("a"))
            issuer.error = ConnectionError("down")
            with pytest.raises(ConnectionError):
                await keeper.get("a")

    run(scenario)


def test_secrets_do_not_show(caplog):
    async def scenario(issuer):
        caplog.set_level(logging.DEBUG)
        async with issuer.keeper() as keeper:
            token = await keeper.get("a")
            shown = f"{token} {token!r} {Grant('secret-9', 5, 'refresh-9')} {vars(keeper)}"
            issuer.error, issuer.now = ConnectionError("down"), 200
            with pytest.raises(ConnectionError) as caught:
                await keeper.get("a")
            shown += f"{caught.value!r}"
            assert "generation=1" in shown
            assert "secret-" not in shown and "refresh-" not in shown
        assert "secret-" not in caplog.text and "refresh-" not in caplog.text

    run(scenario)


def test_a_fetch_that_hangs_ends_with_its_time_limit():
    async def scenario(issuer):
        issuer.gate.clear()
        async with issuer.keeper(fetch_timeout=0.01) as keeper:
            with pytest.raises(TimeoutError):
                await keeper.get("a")
            assert issuer.running == 0

    run(scenario)


def test_a_refresh_value_stays_valid_when_no_new_one_comes():
    async def scenario(issuer):
        seen = []

        async def fetch(identity, refresh):
            seen.append(refresh)
            return Grant("s", 10, "long-lived" if len(seen) == 1 else None)

        async with TokenKeeper(fetch, margin=0, clock=issuer.clock) as keeper:
            for issuer.now in (0, 20, 40):
                await keeper.get("a")
        assert seen == [None, "long-lived", "long-lived"]

    run(scenario)


def test_the_number_of_identities_is_bounded():
    async def scenario(issuer):
        async with issuer.keeper(max_identities=2) as keeper:
            for identity in "abac":  # "b" was not used for longest
                await keeper.get(identity)
            assert issuer.fetches == 3
            await keeper.get("a")
            assert issuer.fetches == 3
            issuer.valid.pop("b")
            await keeper.get("b")
            assert issuer.fetches == 4 and issuer.offences == 0

    run(scenario)


def test_an_identity_with_a_running_fetch_is_never_dropped():
    async def scenario(issuer):
        async with issuer.keeper(max_identities=1) as keeper:
            issuer.gate.clear()
            callers = [asyncio.create_task(keeper.get(name)) for name in "abca"]
            await settle()
            assert issuer.fetches == 3
            issuer.gate.set()
            await asyncio.gather(*callers)
            assert issuer.offences == 0

    run(scenario)


def test_closing_lets_a_running_fetch_end_and_then_refuses():
    async def scenario(issuer):
        keeper = issuer.keeper()
        issuer.gate.clear()
        caller = asyncio.create_task(keeper.get("a"))
        await settle()
        closing = asyncio.create_task(keeper.aclose())
        await settle()
        assert not closing.done()
        issuer.gate.set()
        await closing
        assert issuer.valid == {"a": "refresh-1"}
        for attempt in (caller, keeper.get("a")):
            with pytest.raises(RuntimeError, match="closed"):
                await attempt
        await keeper.aclose()

    run(scenario)


def test_closing_does_not_wait_for_ever():
    async def scenario(issuer):
        keeper = issuer.keeper()
        issuer.gate.clear()
        caller = asyncio.create_task(keeper.get("a"))
        await settle()
        await keeper.aclose(grace=0.01)
        assert issuer.running == 0
        with pytest.raises(RuntimeError, match="closed"):
            await caller

    run(scenario)


@pytest.mark.parametrize(
    "options",
    [{"margin": -1}, {"retry_after": -1}, {"fetch_timeout": 0}, {"max_identities": 0}],
)
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError, match=next(iter(options))):
        TokenKeeper(lambda identity, refresh: None, **options)


def test_the_same_answers_as_a_fetch_for_each_call():
    async def scenario(issuer):
        pick = random.Random(3)
        steps = [(pick.uniform(0, 60), pick.choice("ab"), n) for n in range(200)]
        ends = {}

        async def fetch(identity, refresh):
            grant = await issuer.fetch(identity, issuer.valid.get(identity))
            ends[grant.secret] = issuer.now + grant.expires_in
            return grant

        async def answers(keeper):
            found = []
            for wait, identity, number in steps:
                issuer.now += wait

                async def use(secret, number=number):
                    if issuer.now >= ends[secret]:
                        raise TokenRefused
                    return number * 2

                found.append(await keeper.call(identity, use))
            await keeper.aclose()
            return found

        expected = await answers(baseline.FetchEachTime(fetch))
        assert issuer.fetches == 200
        assert await answers(baseline.UntilRefused(fetch)) == expected
        issuer.fetches = 0
        assert await answers(TokenKeeper(fetch, margin=5, clock=issuer.clock)) == expected
        assert issuer.fetches < 200

    run(scenario)
