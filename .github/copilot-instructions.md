# Copilot Instructions for cachetools

Memoizing collections and decorators. Pure Python ≥ 3.10, no runtime dependencies,
inline type stubs. `master` is the release branch, this one maintains 7.3.

## Ground Rules

- **Run everything through `tox`** (`tox -e <env> -- <posargs>`), never bare `pytest`,
  `ruff` or `pyright`. CI runs CPython 3.10–3.15, free-threaded 3.13t–3.15t and PyPy.
- **Do not edit `CHANGELOG.rst` or bump `__version__`** unless the maintainer asks.
- **Pickling caches is unsupported.** It happens to work (`test_pickle*`), but the
  format may change in any release. Do not document, advertise or build on it.
- PRs reference an open issue, in separate commits
  (`Fix`/`Tests for`/`Docs for #123: ...`). New behavior needs tests, user-visible
  features doctested docs in `docs/index.rst`; keep the `README.rst` examples in sync.
- Docs: wrap at column 70, two spaces after a sentence, no semicolons. Changelog entries
  are imperative one-liners with ``double backticks`` and no issue numbers, tagged
  "(breaking change)", "(potentially breaking change)" or "(broken since vX.Y.Z)",
  checked on that tag and the one before (1.x imports once the `collections` ABC aliases
  are restored); docs, test and speed-up work is one "Minor/Various ..." line each.
- Prefer clarity and performance over DRY: the decorator modules duplicate one wrapper
  per lock/condition/info combination. Apply changes to **all** variants.
- Scratch files go in `.cache/tmp/`, never `/tmp`; remove them when done.

## Architecture

**Caches** (`__init__.py`): a value's size must not change after insertion, and the
default `getsizeof` is never called. Subclasses override `__setitem__`, `__delitem__`,
`popitem()`, `clear()` and optionally `__getitem__`; after the parent `__getitem__`,
check the subclass's own bookkeeping, since `__missing__` may not store the item.
`popitem()` evicts via `del self[key]`, so `__delitem__` overrides see evictions.
`items()` and `values()` count as a use of every item; inspect with `list(cache)`.
`LFUCache` keeps an `OrderedDict` per use count. Timed caches freeze time per operation
through a re-entrant `_Timer` and expire lazily: `__len__`, `__repr__` and `currsize`
call `expire()`, `clear()` does not, and every insert and `popitem()` must keep calling
this documented hook. `TTLCache.expire()` stops at the first live link, so no item may
expire before one set earlier (#489). `LFUCache` and `TTLCache` links pickle without
`next`/`prev` (#474); `__copy__` shares `__dict__`, then each class replaces its own
state.

**`@cached`** (`_cached.py`): one closure per variant; `condition` without `lock` serves
as both. Call `functools.update_wrapper()` *before* setting wrapper attributes
(stacking). `info=False` sets `cache_info = None`; `cache=None` is deprecated.

**`@cachedmethod`** (`_cachedmethod.py`, `_descriptor.py`): each variant defines a
`Descriptor` with a per-instance `Wrapper` stored in `obj.__dict__`; A missing or
read-only `__dict__` raises `TypeError` from `info=True` descriptors; `info=False` ones
(`_ClassMethodDescriptor`) warn and run a throwaway `Wrapper`, as does their
**deprecated** `@classmethod` use. Class access returns an `_Unbound` object, not a
function, so `create_autospec()` strips the receiver (#443). Pickle and deepcopy rebuild
wrappers through their descriptor (#417), so counters reset; `_MethodDescriptor._lookup`
must stay importable. Receivers and pending dicts are positional-only, so methods may
take `self` or `pending` keyword arguments (#451).

**Shared**: wrappers swallow `ValueError` on store; locked variants release the lock
while computing. Condition variants track pending keys per wrapper, mapped to the
calling thread, so same-key recursion runs uncached. A separate `condition` must be
built on the `lock`; `func.py` passes both, as `with cond:` runs Python-level methods.

**Type stubs**: no annotations in `.py` files. `@overload`s put `info=False` (default)
first. `_cachedmethod_unbound.__call__` keeps a receiver-less overload for deprecated
`@classmethod` use; `tests/test_classmethod.py` must stay type-clean.

## Tests

- One `TestCase` per cache type on `CacheTestMixin[Cls]` (timed: `TimedCacheTestMixin`
  with a manual `Timer`) with `Cache = Cls`; shared tests build caches via
  `self.cache()` / `typed_cache()`. Objects pickled by name must be module-level.
- Stub checks need annotated tests without `# type: ignore` or `Callable[..., Any]`.
- Threading tests join with `TIMEOUT` and assert the thread finished. Copy, deep-copy
  and pickle caches in a used state, with `pickle._Pickler` too.
- Performance: `timeit`, best of 7, pinned core, no VM; never trade hooks for speed.

## Code Review

- Reviews **amend `.github/copilot-review.md` in place** (header: date, commit, CI
  status, coverage, what was verified). A review changes nothing; fix only when asked.
- Findings are tables ordered High to Info (`# | Priority | Location | Finding`), under
  100 lines in all, one or two sentences per row. **Resolved issues are removed**, and
  no row restates *Maintainer Decisions* or accepted design.
- Run `git status` and `git log` first, name the reviewed tree by its base commit, and
  re-probe old rows. List only interpreters actually run and mark what was not verified.
- Thorough reviews fuzz the caches against the last release and their copies against a
  deep copy, each from a fresh source (a shallow copy shares its timer). Confirm a test
  gap by removing the guarded line for one whole-suite run.
- Porting from 8.x: try each commit on a scratch worktree and port only what a probe
  shows to hold here, without pickle docs or anything on `@classmethod` or outer
  wrappers.

## Maintainer Decisions (do not re-raise)

- Pickling and deep-copying objects that use `@cachedmethod` must keep working (#417).
  `copy.copy()` of such an instance shares an active wrapper; accepted and documented.
- A shallow copy of a cache shares all attributes with the original; a subclass with
  mutable state of its own extends `__copy__()` (#473).
- Stacking `@cachedmethod` is unsupported; a `Wrapper` built per class call is accepted.
- A `condition` must provide the full `threading.Condition` interface, although only
  `wait()` and `notify_all()` are called. Do not propose relaxing the protocol.
- Timed caches freeze time while an iterator is suspended; changing it would be
  breaking. `dict(cache)` on one may raise `KeyError`, as documented.
