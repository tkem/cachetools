# Code Review — cachetools 8.0.5 with `cachetools.aio`

**Date:** 2026-12-20, `__version__` 8.0.5, changelog dated 2026-12-01
**Reviewed:** `wip/aio`: `b8a9bd9` "Prepare v8.0.5." (tagged `v8.0.5`), the review
commits, "Initial cachetools.aio implementation." and this review commit (async tests
synced with the sync ones; `lock` and `condition` **TBD**). Reports since 8.0.5: #490 and
#493 are verified below, PRs #491 (closed) and #492 (docs) were not reviewed; none is
about `cachetools.aio`.

**CI status:** `tox -p auto` passes on CPython 3.14.4 (590 passed, 8 skipped, pyright 0
errors, 0 warnings), `py` on 3.11.15, 3.12.13 and PyPy 3.11.15; 3.13 not run. Actions is
green for the pushed `wip/aio` head (same sources and tests), not run for this tree.
**Coverage:** 100% on 3.11, 3.12 and PyPy; 3.14 lacks `_descriptor.py:36`.

## Code — Potential Issues

| # | Priority | Location | Finding |
|---|----------|----------|---------|
| 1 | Medium | `_acached.py` `_wrapper` | `update_wrapper()` runs after the wrapper's attributes are set, so `@acached` stacked over `@acached` takes over the inner wrapper's `cache`, `cache_key`, `cache_clear()` and `cache_info()`: clearing the outer wrapper emptied the inner cache and left the outer one filled. Updating first, as `_cached.py` does, makes the skipped `test_stacked_decorators` pass. |
| 2 | Medium | `_acachedmethod.py` wrappers, `_Unbound` | `inspect.iscoroutinefunction()` is false for `obj.method` and `Cls.method` (true for `@acached` wrappers), so `create_autospec()` returns mocks that cannot be awaited (`test_autospec`, skipped) and callers testing for coroutine functions take them for sync ones. With `inspect.markcoroutinefunction()` on both objects the test passes on 3.14 (probed on 3.12, too); 3.11 has no such function. |
| 3 | Low | `aio.py` `acached` / `acachedmethod` | Nothing is checked at decoration time (`FIXME` in the code): `classmethod`, `property` and `None` are accepted and fail at the first call (`'classmethod' object is not callable`; `test_inner_decorator`, skipped), and a sync function or an async generator runs on every call before `await` raises `TypeError`, with nothing cached. |
| 4 | Low | wrapper `__init__` in `_cached.py`, `_cachedmethod.py`, `_acachedmethod.py` | `update_wrapper()` copies the wrapped function's `__dict__`, and a copied `cache_clear` or `cache_info` shadows the wrapper's methods. On PyPy, where `functools.lru_cache` is a Python function, `@cached` and `@cachedmethod` stacked over it clear and report the inner cache (`@cached` since 8.0.0, `@cachedmethod` on 7.3.6 already); `@acachedmethod` over `@acached` does so on every interpreter. |
| 5 | Low | `_descriptor.py` `_Unbound.__pop_receiver` | The receiver's name is set to `""` before the signature is read, so concurrent first calls of `Cls.method(self=obj)` can raise `TypeError` ("without an instance"). With eight threads behind a barrier, 84 of 300 rounds failed at a 1 µs switch interval on 3.14 (102 on 3.11), none of 2000 at the default; free-threaded builds not run. Reported with open PR #490, whose fix was not reviewed here. |
| 6 | Info | `aio.py`, `aio.pyi` | `lock` and `condition` are TBD (marked there and in both test files; `_acached.py` lists the options). Until then, concurrent calls with one key each run the function and return their own result, and the last one to finish stays cached: three tasks, three misses. |
| 7 | Info | `_acached.py`, `_acachedmethod.py`, `_descriptor.py` | Neither async wrapper has a `repr` of its own (`test_decorator_repr`, skipped): `@acached` wrappers are plain functions, not objects as in `_cached.py`, and `_AsyncWrapperBase` lacks `__repr__`. The shared error messages and the class-access `repr` say `@cachedmethod`. |
| 8 | Info | `_decorator.py:72, 191` via `@cachedmethod` | Pending keys are tracked per instance wrapper, not per cache or condition, so sharing both does not prevent duplicate work. An event-controlled probe with deliberately colliding keys and different results returned both values and left the last writer's result cached. |

## Performance

CPython 3.14.4, ns per operation, best of 7 (`timeit`, one pinned core, about ±5%),
measured 2026-11-15 on bare metal with `.github/copilot-bench.py`. Caches hold 100
items (`maxsize=100` for evicting inserts, new keys from `itertools.count()`, 20 ns
included); decorators use `LRUCache(1024)`, method calls include the `obj.method` lookup.

| Operation | `dict` | `Cache` | `LRU` | `LFU` | `TTL` | `TLRU` |
|---|---|---|---|---|---|---|
| get hit | 13 | 27 | 65 | 143 | 180 | 184 |
| contains | 13 | 36 | 36 | 36 | 135 | 137 |
| get miss (`KeyError`) | 66 | 257 | 339 | 341 | 433 | 440 |
| set, existing key | 14 | 66 | 107 | 173 | 435 | 662 |
| set, evicting | 111 | 336 | 396 | 492 | 1152 | 1674 |

| Decorator call | hit | evicting miss |
|---|---|---|
| `@cached` | 247 | 1337 |
| `@cached(lock=Lock())` | 326 | 1599 |
| `@cached(condition=Condition())` | 425 | 2076 |
| `@cached(lock=lock, condition=Condition(lock))` | 369 | 1946 |
| `@cached(info=True)` | 292 | 1401 |
| `@cached` on a method (bound) | 365 | |
| `@cachedmethod` | 331 | 1472 |
| `@cachedmethod(condition=...)` | 616 | 2392 |
| `@cachedmethod(info=True)` | 375 | 1537 |
| `cachetools.func.lru_cache` | 408 | 1873 |
| `@acached` | 230 | 1296 |
| `@acached(info=True)` | 254 | 1355 |
| `@acachedmethod` | 354 | 1600 |
| `@acachedmethod(info=True)` | 405 | 1660 |
| `functools.lru_cache` (C) | 28 | 82 |

`FIFOCache` evicting 413, `RRCache` 556, `Cache` update with `getsizeof` 132;
`hashkey(1, 2, 3)` 46, `hashkey(1, 2, a=3)` 212, `typedkey(1, 2, 3)` 155. `copy.copy()`
of 1000 items, in µs: `dict` 2.4, `Cache` 2.8, `FIFOCache` 36, `LRUCache` 36, `LFUCache`
80, `RRCache` 7, `TTLCache` 214, `TLRUCache` 246. `list()` of 1000 items: 3.7 for the
untimed cache classes, `TTLCache` 195, `TLRUCache` 197; `list(c.items())`, one run on
2026-11-28 like the lock-plus-condition row: `Cache` 53, `LRUCache` 115, `LFUCache` 273,
`TTLCache` 430, `TLRUCache` 440. The condition and `func.lru_cache` rows and the
class-call figure are from 2026-11-25, the `TTLCache` existing-key and copy figures from
2026-11-30 (after #489) and the async rows from 2026-12-20, each best of three runs. The
async loops await without an event loop, where an undecorated `async def` call costs 45
and a plain call 16. Timed-cache hit and contains figures vary by 20 ns between processes.

| # | Priority | Location | Finding |
|---|----------|----------|---------|
| 1 | Info | `_cachedmethod.py` `_WrapperBase` properties | A `@cachedmethod` hit costs 331 ns against 247 for `@cached`: the user's `cache(self)` is called on every call and the key goes through `functools.partial`. First call on a new instance 1967 ns, class call 2249. |
| 2 | Info | `_acachedmethod.py` `_AsyncWrapperBase.cache_key` | An `@acachedmethod` hit costs 354 ns against 230 for `@acached`. Besides the `cache(self)` call, `cache_key` is read through a property here: storing the key as an instance attribute, as `_cachedmethod.py` does, saved about 25 ns per call in a temporary edit. |

## Type Stubs

| # | Priority | Finding |
|---|----------|---------|
| 1 | Medium | In `aio.pyi`, calls of both async wrappers and of `Cls.method` return `Awaitable[_R]`, though each returns a coroutine: pyright rejects `asyncio.create_task(f(1))` and `create_task(obj.method(1))` ("Awaitable[int]" is not assignable to "Coroutine[Any, Any, _T]"), while `await`, `gather()`, `wait_for()` and `ensure_future()` are accepted. |
| 2 | Info | Overriding a `@cachedmethod` or `@cached` method with a plain method in a subclass is a pyright error (`reportIncompatibleVariableOverride`), exactly as for `functools.lru_cache` with typeshed: the override drops `cache_clear()` and the cache attributes. It works at runtime and is tested (`test_undecorated_override`); six `# type: ignore` comments in `tests/test_cachedmethod.py` cover it. |
| 3 | Info | `_cachedmethod_unbound.__call__` takes the receiver positional-only, so `Cls.method(self=obj, ...)` works at runtime but needs `# type: ignore` ("Expected 1 more positional argument"). |

## Tests — Gaps

| # | Priority | Finding |
|---|----------|---------|
| 1 | Low | Eight async tests are skipped with a `FIXME` reason: `test_decorator_repr` (five classes), `test_stacked_decorators`, `test_autospec` and `test_inner_decorator` (Code #1, #2, #3 and #7). Each fails without its marker for the reason given, and all but the three `@acached` `repr` ones pass with the fixes tried for those rows. |
| 2 | Low | No test guards the documented `LRUCache` behavior that iterating `items()` or `values()` leaves it discarding in insertion order (#493, open PR #494): with both views reading the data directly for one run, only `test_timed_iter_atomic` fails, for `TTLCache` and `TLRUCache`. |
| 3 | Low | No async test awaits two calls at once, cancels one or wraps a function that raises (`error_func` in `test_acached.py` is unused), so nothing pins the behavior described in Code #6. The sync tests missing here are those for `lock` and `condition` (TBD) and the `@acached` one named in Tests #4. |
| 4 | Info | `test_self_keyword` (#451) covers the default `@cached`, `@cachedmethod` and `@acachedmethod` wrappers and the class call only, not the lock, condition and `info` variants; `@acached` has no such test. |

## Docs (`docs/index.rst`)

| # | Priority | Finding |
|---|----------|---------|
| 1 | Low | `cachetools.aio` has no section in `docs/index.rst` and no changelog entry, and `README.rst` still lists only `asyncache` and `cachetools-async` for use with asyncio. |
