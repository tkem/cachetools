# Code Review — cachetools 8.0.5

**Date:** 2026-12-20, `__version__` 8.0.5, changelog dated 2026-12-01
**Reviewed:** `develop` at `b8a9bd9` "Prepare v8.0.5.", tagged `v8.0.5`, plus the review
commits; `master` is level with `develop`. Of the reports since, #490 and #493 are
verified below; PRs #491 (closed) and #492 (docs) were not reviewed.

**CI status:** `tox -p auto` passes on CPython 3.14.4 (500 tests, pyright 0 errors, 0
warnings), `py` on 3.11.15 and 3.12.13; PyPy and 3.13 not run here. Actions is green for
`b8a9bd9` and for the last review commit on `master` (3.11–3.15, 3.13t–3.15t, PyPy 3.11).
**Coverage:** 100% on 3.11 and 3.12; 3.14 lacks `_descriptor.py:36`.

## Code — Potential Issues

| # | Priority | Location | Finding |
|---|----------|----------|---------|
| 1 | Low | `_descriptor.py` `_Unbound.__pop_receiver` | The receiver's name is set to `""` before the signature is read, so concurrent first calls of `Cls.method(self=obj)` can raise `TypeError` ("without an instance"). With eight threads behind a barrier, 84 of 300 rounds failed at a 1 µs switch interval on 3.14 (102 on 3.11), none of 2000 at the default; free-threaded builds not run. Reported with open PR #490, whose fix was not reviewed here. |
| 2 | Info | `Cache` (inherited `items()` / `values()`) | Iterating either view (or `dict(cache)`, or comparing caches with `==`) reads through `__getitem__` and counts as a use of every item; `keys()`, `in` and `repr()` do not. In practice only `LRUCache` is affected (it then evicts in insertion order, as documented): `TTLCache` and `TLRUCache` only while they evict by least recent use, `LFUCache` only in ties, the other classes not at all; reading without counting as a use would be a potentially breaking change. |
| 3 | Info | `_decorator.py:72, 191` via `@cachedmethod` | Pending keys are tracked per instance wrapper, not per cache or condition, so sharing both does not prevent duplicate work. An event-controlled probe with deliberately colliding keys and different results returned both values and left the last writer's result cached. |

## Performance

CPython 3.14.4, ns per operation, best of 7 (`timeit`, one pinned core, about ±5%),
measured 2026-11-15 on bare metal with `.github/copilot-bench.py`. Caches hold 100
items (`maxsize=100` for evicting inserts, new keys from `itertools.count()`, 20 ns
included); decorators use `LRUCache(1024)`, method calls include the attribute lookup
(`obj.method(1)`).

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
| `functools.lru_cache` (C) | 28 | 82 |

`FIFOCache` evicting 413, `RRCache` 556, `Cache` update with `getsizeof` 132;
`hashkey(1, 2, 3)` 46, `hashkey(1, 2, a=3)` 212, `typedkey(1, 2, 3)` 155. `copy.copy()`
of 1000 items, in µs: `dict` 2.4, `Cache` 2.8, `FIFOCache` 36, `LRUCache` 36, `LFUCache`
80, `RRCache` 7, `TTLCache` 214, `TLRUCache` 246. `list()` of 1000 items: 3.7 for the
untimed cache classes, `TTLCache` 195, `TLRUCache` 197; `list(c.items())`, one run on
2026-11-28 like the lock-plus-condition row: `Cache` 53, `LRUCache` 115, `LFUCache` 273,
`TTLCache` 430, `TLRUCache` 440 (1000-item rows differ by up to 15% between runs). The
condition and `func.lru_cache` rows and the class-call figure are from 2026-11-25 (best
of three runs; the other decorator rows agree within 4%). The `TTLCache` existing-key
and copy figures are from 2026-11-30 (best of three runs, after #489). Timed-cache hit
and contains figures vary by 20 ns between processes.

| # | Priority | Location | Finding |
|---|----------|----------|---------|
| 1 | Info | `_cached.py` `_WrapperBase.__get__` | A hit through a method costs 365 ns against 247 for a direct call: each attribute access runs the Python-level `__get__` and builds a `types.MethodType`. |
| 2 | Info | `TTLCache.__setitem__` / `popitem` (and `TLRUCache`) | An evicting insert costs 1152 ns against 396 for `LRUCache` (TLRU 1674): `expire()` runs twice, the `_Timer` is entered twice (three times in `TLRUCache`) and `del self[key]` re-checks expiry. Skipping these would let a direct `popitem()` return an expired item or hide evictions from `__delitem__` overrides. |
| 3 | Info | `_cachedmethod.py` `_WrapperBase` properties | A `@cachedmethod` hit costs 331 ns against 247 for `@cached`: the user's `cache(self)` is called on every call and the key goes through `functools.partial`. First call on a new instance 1967 ns, class call 2249. |
| 4 | Info | `LFUCache.__touch` | A hit that moves its key to the next use-count link costs 232 ns against 143 for a key alone in its link. Evicting inserts stay flat with size: 543 ns at `maxsize` 10 000, 541 at 100 000. |
| 5 | Info | `TTLCache.__iter__` / `TLRUCache.__iter__` | Listing a timed cache costs about 195 ns per key against 4 for the other classes: each key from the snapshot is looked up again and enters the timer. |
| 6 | Info | condition variants of `@cached` / `@cachedmethod` | With `condition` alone, every `with` on the lock runs the Python-level `Condition.__enter__()` and `__exit__()`, about 50 ns each time (once per hit, three times per miss). Passing `lock=` and `condition=Condition(lock)` avoids it, as `func.py` does since #485 and the `cached` docs now note. |

## Type Stubs

| # | Priority | Finding |
|---|----------|---------|
| 1 | Info | Overriding a `@cachedmethod` or `@cached` method with a plain method in a subclass is a pyright error (`reportIncompatibleVariableOverride`), exactly as for `functools.lru_cache` with typeshed: the override drops `cache_clear()` and the cache attributes. It works at runtime and is tested (`test_undecorated_override`); six `# type: ignore` comments in `tests/test_cachedmethod.py` cover it. |
| 2 | Info | `_cachedmethod_unbound.__call__` takes the receiver positional-only, so `Cls.method(self=obj, ...)` works at runtime but needs `# type: ignore` ("Expected 1 more positional argument"). |
| 3 | Info | `@cachedmethod` over `@classmethod` type-checks (pyright reports nothing), but raises `TypeError` when the class is defined; over `@property` pyright does report it. |
| 4 | Info | `@classmethod` over `@cached` or `func.*_cache` type-checks falsely: calls through the class or an instance report "Argument missing for parameter" (pyright), though they work at runtime. |

## Tests — Gaps

| # | Priority | Finding |
|---|----------|---------|
| 1 | Low | No test guards the documented `LRUCache` behavior that iterating `items()` or `values()` leaves it discarding in insertion order (#493, open PR #494): with both views reading the data directly for one run, only `test_timed_iter_atomic` fails, for `TTLCache` and `TLRUCache`. |
| 2 | Info | `test_self_keyword` (#451) covers the default `@cached` and `@cachedmethod` wrappers and the class call only, not the lock, condition and `info` variants. |
| 3 | Info | The pickle tests cover protocols 2 to 5 with the C pickler only, which without the #474 fix fails on 3.11 alone (checked by removing it for one run on 3.11 and 3.14). Elsewhere only the deep-copy arms guard it (`test_lfu_copy_use_counts`, `TTLCacheTest.test_deepcopy_maxsize`). Pickling with `pickle._Pickler` as well fails without the fix on 3.14, too. |
| 4 | Info | The timed tests build caches through the `cache()` factories, which pass `**kwargs`: with the constructor keywords renamed in the stub, pyright reports 18 errors in `tests/` against 46 at 8.0.3. Every keyword is still caught, but each `getsizeof` keyword by a single test line; renamed methods and properties are caught more often than at 8.0.3 (26 against 17, and 85 against 64). |

## Docs (`docs/index.rst`)

| # | Priority | Finding |
|---|----------|---------|
| 1 | Info | The `README.rst` PyOWM and `get_pep` snippets are outside the Sphinx doctest run and were not rerun here. |
