# Code Review — cachetools 7.3.6

**Date:** 2026-12-01
**Reviewed:** `dev/v7.3.x` at `8e10b9f` ("Release v7.3.6.", tagged `v7.3.6`,
`__version__` 7.3.6, changelog dated 2026-12-01), plus this review commit. Since
`v7.3.5` the #489 fix, timed-cache tests, docs and a package classifier were added.

**CI status:** `tox -p auto` passes on CPython 3.14.4 (476 tests, pyright 0 errors, 0
warnings); `py` also passes on 3.10.20, 3.11.15 and 3.12.13. PyPy and 3.13 not run here.
GitHub Actions is green for `8e10b9f` (3.10–3.15, 3.13t–3.15t, PyPy 3.10 and 3.11).

**Coverage:** 100% except `_cachedmethod.py:22` and `_descriptor.py:79` on 3.14, and six
lines of the deprecated `@classmethod` path on 3.10 to 3.12.

**Verified:** a random trace of all seven cache classes against `v7.3.5` (2100 runs:
identical with a monotonic timer; with a timer stepping backwards 172 runs break `len()`
on 7.3.5 and none here); 8400 copies, deep copies and pickles against a deep copy; all
decorator variants probed for exceptions, odd arguments and threads; test gaps by
removing one line per whole-suite run, which the ported timed-cache tests now catch for
all seven lines found. Code rows: last probed 2026-11-29. The changelog's "(broken since
v1.1.4)": a #489 reproducer raises `KeyError` on `v1.1.4` and `v7.3.5`, not on `v1.1.3`.

## Code — Potential Issues

| # | Priority | Location | Finding |
|---|----------|----------|---------|
| 1 | Info | `_cachedmethod.py` condition variants | Pending keys are tracked per instance, so two instances sharing one cache and condition do not coordinate pending keys. |
| 2 | Info | `Cache` (inherited `items()` / `values()`) | Iterating either view (or `dict(cache)`) counts as a use of every item, which in practice changes `LRUCache` eviction order; documented since 7.3.4. |
| 3 | Info | `Cache.__copy__` | A shallow copy takes attributes from `__dict__` only, so those a subclass declares in `__slots__` are missing from the copy (`AttributeError`), where `copy.deepcopy()` keeps them. |
| 4 | Info | `_descriptor.py` `_Unbound.__call__` | A wrong receiver (`Cls.method(1)`) raises `TypeError` "No `__dict__` attribute on 'int' instance" with `info=True`; with `info=False` it warns (`DeprecationWarning`) and fails inside `cache(self)`. |
| 5 | Info | `cachedmethod` with a non-mapping `cache(self)` | `None` fails on the first call with `TypeError` from the subscript; `cache_info()` reports "must return a mutable mapping". |
| 6 | Info | `RRCache` | A deep-copied `RRCache` with the default `choice` gets a clone of the `random` module's generator and replays its sequence. |
| 7 | Info | `_MethodDescriptor._lookup`, `LFUCache._Link.keys`, `_Unbound` creation | An instance pickle loaded while `Cls.method` is patched keeps the patch if that is a function, and fails with `AttributeError` if it is a `MagicMock` or another non-descriptor; an `LFUCache` pickled with 7.2.8 or earlier fails on its first insert or eviction (`TypeError`); lazy `_Unbound` creation is unsynchronized (benign, by reading). |

## Performance

CPython 3.14.4, ns per operation, best of 7 (`timeit`, one pinned core, about ±5%), one
run on 2026-11-30 with the 8.x line's benchmark script; caches hold 100 items.

| Operation | `dict` | `Cache` | `LRU` | `LFU` | `TTL` | `TLRU` |
|---|---|---|---|---|---|---|
| get hit | 13 | 26 | 65 | 138 | 179 | 180 |
| contains | 13 | 35 | 35 | 35 | 133 | 135 |
| get miss (`KeyError`) | 67 | 258 | 333 | 336 | 430 | 429 |
| set, existing key | 14 | 64 | 106 | 171 | 419 | 647 |
| set, evicting | 111 | 335 | 392 | 488 | 1106 | 1575 |

| Decorator call | hit | evicting miss |
|---|---|---|
| `@cached` | 261 | 1333 |
| `@cached(lock=Lock())` | 328 | 1571 |
| `@cached(condition=Condition())` | 421 | 2055 |
| `@cached(lock=lock, condition=Condition(lock))` | 354 | 1887 |
| `@cached(info=True)` | 280 | 1364 |
| `@cachedmethod` | 574 | 1850 |
| `@cachedmethod(condition=...)` | 796 | 2698 |
| `@cachedmethod(info=True)` | 505 | 1803 |
| `cachetools.func.lru_cache` | 372 | 1804 |
| `functools.lru_cache` (C) | 28 | 83 |

`FIFOCache` evicting 411, `RRCache` 545; `hashkey(1, 2, 3)` 90, `typedkey(1, 2, 3)` 434.
`copy.copy()` of a 1000-item `TTLCache` costs 218 µs and `list()` 198. The #489 fix left
`TTLCache` inserts within noise of 7.3.5.

| # | Priority | Location | Finding |
|---|----------|----------|---------|
| 1 | Info | `TTLCache.__setitem__` / `popitem` (and `TLRUCache`) | An evicting insert costs 1106 ns against 392 for `LRUCache` (TLRU 1575): `expire()` runs twice and `del self[key]` re-checks expiry. Skipping these would let a direct `popitem()` return an expired item or hide evictions from `__delitem__` overrides. |
| 2 | Info | `_cachedmethod.py` `Wrapper.__call__` | A `@cachedmethod` hit costs 574 ns against 261 for `@cached`, and 505 with `info=True`: only the `info=False` descriptors derive from `_ClassMethodDescriptor`, kept for deprecated `@classmethod` use. First call on a new instance 2567 ns, class call 2698. |
| 3 | Info | `LFUCache.__touch` | A hit that moves its key to the next use-count link costs 232 ns against 138 for a key alone in its link. Evicting inserts stay flat with size: 537 ns at `maxsize` 10 000, 528 at 100 000. |
| 4 | Info | `cachetools.func` | An `lru_cache` hit costs 372 ns against 28 for `functools.lru_cache`: condition and `info=True` on every call. Passing the lock separately since #485 saves about 60 ns of that. |
| 5 | Info | `keys.typedkey` | 434 ns against 90 for `hashkey(1, 2, 3)`: two `_HashedTuple` allocations and a generator. Rarely hot. |

## Type Stubs

| # | Priority | Finding |
|---|----------|---------|
| 1 | Info | `_cachedmethod_unbound.__call__` keeps a receiver-less overload for deprecated `@classmethod` calls, so a missing instance on `Cls.method(arg)` is not reported. The receiver is positional-only, so `Cls.method(self=obj, ...)` works at runtime but needs `# type: ignore`. |
| 2 | Info | `@cached(info=False)` wrappers have `cache_info = None` at runtime, which `_cached_wrapper` does not declare. |
| 3 | Info | `@classmethod` over `@cached` or `func.*_cache` reports a false "Argument missing" error. |

## Tests — Gaps

| # | Priority | Finding |
|---|----------|---------|
| 1 | Low | A `self` keyword argument (#451) is tested only through the deprecated `@classmethod` path of the unlocked variant (`test_classmethod.py` `test_self_keyword`): with `/` removed from all six `Wrapper.__call__` methods, the suite still passes. |
| 2 | Low | `UnboundMethodTest` covers class access for the unlocked variants only, not for `lock` or `condition`. |
| 3 | Info | Apart from `test_timed_pickle_expire`, the pickle tests use the default protocol, and all use the C pickler only, which without the #474 fix fails on 3.10 and 3.11 but not on 3.12 or 3.14. There only the two deep-copy tests guard it. |

## Docs (`docs/index.rst`)

| # | Priority | Finding |
|---|----------|---------|
| 1 | Low | The `@cachedmethod` docs do not say that class access (`Cls.method`) yields a callable without `cache_clear()` / `cache_info()`, or that deep-copying an instance resets its `cache_info()` counters. |

## Changelog

| # | Priority | Finding |
|---|----------|---------|
| 1 | Low | The fix for methods taking a `self` keyword argument (#451) appears in no section; it shipped in 7.2.8 for instance calls and for `@classmethod` use up to Python 3.12, and in 7.3.0 for `@classmethod` use on 3.13 and later. |
