# Expiring credential

`caching.expiring_credential`

## Problem

A service wants an access token with each call. Fetching one for every call doubles the round
trips and can hit the issuer's rate limit. Keeping one until it is refused makes a call fail each
time a token ends, and then all callers fetch a new one at once. If the issuer hands out refresh
values that work a single time, two fetches at once can even lock the account out.

## When to use it

- Tokens have a known lifetime and are used for many calls.
- Several coroutines call the service at the same time, for one or for many accounts.

## Approach

Keep the token until a margin before its own end. Then one fetch replaces it, and everybody who
needs a token meanwhile waits for that fetch. A refusal is the exception: it drops the refused
token, and the call is tried once more.

## Baseline implementation

[baseline.py](baseline.py) has both usual ways: `FetchEachTime` gets a token for every call, and
`UntilRefused` keeps one until the service refuses it.

## Optimized implementation

[optimized.py](optimized.py), `TokenKeeper`, for `asyncio`:

1. `get` returns the kept token while there is more than `margin` seconds left. The life counts
   from the start of the fetch, so a slow answer cannot make a token look younger than it is.
2. Otherwise one fetch runs for that identity, in a task that belongs to the keeper. A caller that
   is cancelled does not stop it, so a refresh value is neither used twice nor lost.
3. If the fetch fails and the old token is still good, the old one is used. The next attempt waits
   `retry_after` seconds. A token past its end is never handed out.
4. `refused(identity, token)` drops that token only. A caller that reports late, when a newer one is
   already there, changes nothing.
5. `call(identity, use)` does all of it: `use` raises `TokenRefused` when the service says no, and
   is then run once more with a new token.
6. Secrets are left out of the `repr` of `Token` and `Grant`. The module logs nothing.

## Usage

```python
import asyncio
from velopt.caching import Grant, TokenKeeper, TokenRefused


async def fetch(account, refresh):
    # Ask the issuer here; `refresh` is the value of the last grant, or None at first.
    return Grant("a-secret", expires_in=3600, refresh="for-the-next-time")


async def list_invoices(secret):
    status = 200  # send the request with this secret
    if status == 401:
        raise TokenRefused
    return ["invoice 1"]


async def main():
    async with TokenKeeper(fetch, margin=60) as keeper:
        print(await keeper.call("account-7", list_invoices))
        print(await keeper.get("account-7"))  # the secret is not shown


asyncio.run(main())
```

Run the example with `velopt demo caching.expiring_credential`.

## Benchmark

```bash
velopt bench caching.expiring_credential --quick
```

Ten callers a second use two accounts while many tokens end, on a clock moved by the benchmark. The
answers must be equal; what counts is the number of fetches and of refused calls.

## Time complexity

O(1) for a kept token. The number of fetches depends on the lifetime of a token and not on the
number of calls.

## Space complexity

One token and one refresh value for each identity, for at most `max_identities` of them.

## Trade-offs

- A margin gives away the last part of each token's life. It must be longer than one call takes,
  because the service checks the token when the call arrives there.
- Within the margin callers wait for the fetch although the old token would still do. If that delay
  matters, let a background task call `get` every few seconds: the wait then mostly falls on it.
- For one call an hour it saves nothing.

## Limitations

- `fetch_timeout` ends a fetch that hangs. It is then unknown whether the issuer had already used
  up the refresh value; the next fetch gets the same one, and should fall back to a full sign-in
  when the issuer rejects it.
- If a refresh value must survive a restart, `fetch` has to store it before it returns. An identity
  that is dropped because there are more than `max_identities` loses its refresh value here.
- `get` raises what `fetch` raised, `CredentialError` when the new token is already dead, and
  `RuntimeError` after `aclose()`. `aclose()` gives a running fetch a few seconds to end.
- Never use a secret as the identity: identities are keys and may be logged.
- The monotonic clock of some systems stands still while the machine sleeps. A token can then be
  used past its end; the refusal corrects it.
- One event loop, not thread-safe.
- With several processes that share a refresh value which works only once, the one that loses the
  race is rejected. `fetch` must then read the shared store again before it declares the credential
  dead: another process may just have stored a newer value.
- There is no call to sign one identity out, and a fetch that is running at that moment stores its
  token when it ends. Such a token has to be thrown away: use one keeper for each signed-in session
  and close it at sign-out.

## Tests

`tests/caching/expiring_credential` uses an issuer that records every second use of a refresh value.
It covers the exact limits, shared fetches, cancelled callers, failures before and after the end of
a token, late and repeated refusals, hidden secrets, the bound on identities and closing.
