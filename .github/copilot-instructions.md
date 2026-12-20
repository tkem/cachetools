# Copilot Instructions for cachetools

Conventions live in [`AGENTS.md`](../AGENTS.md); this file adds only the review process.

## Code Review

- Reviews **amend `.github/copilot-review.md` in place** (header: date, commit, CI
  status, coverage); no new files, dated sections, change summaries or lists of what was
  verified. A review changes nothing; fix only when asked.
- Findings are tables ordered High, Medium, Low, Info with columns
  `# | Priority | Location | Finding` (no Location outside code and performance),
  renumbered after changes, cited as "Code #3". **Resolved issues are removed.**
- Run `git status` and `git log` first: the maintainer rebases and amends, so base,
  hashes and staged work change. Name the reviewed tree by its base commit (hash,
  subject, release tag if any) plus "this review commit", and cite no other hash (a
  rebase invalidates it): name the issue or the release instead. List only interpreters
  run, and say if Actions ran for the reviewed code. Read a failed job's log, reproduce
  it with the interpreter version named there, and report it even when that fails.
- Keep it brief: under 100 lines, at most ten rows per section, one or two sentences per
  row, numbers only where they decide something, current snapshot only. Drop "no issues"
  sections and, when the file or a section is over its limit, Info rows that only
  restate accepted design. Record settled matters under *Maintainer Decisions*. When
  rewriting a row, keep what the maintainer asked it to say.
- `CHANGELOG.rst` is reviewed, too: imperative one-liners with ``double backticks`` and
  no issue numbers, tagged "(breaking change)", "(potentially breaking change)" or
  "(broken since vX.Y.Z)", the latter reproduced on that tag, not the one before (1.x
  needs the `collections` ABC aliases). Every `Fix #123` commit and user-visible change
  needs exactly one entry (look for duplicates after a rebase), with its side effects
  named; docs, test and speed-up work is one "Minor/Various ... improvements." line
  each. Before a release, check that the heading has the date and matches `__version__`.
  A fix may also be due on `dev/v7.3.x`, whose sections are copied in below 8.0.0.
- Verify before reporting: probe with scripts, and try a suggested fix as a temporary
  edit with the whole suite, timing its worst case too. Write probes as a user would and
  run them on the last release as well: a finding caused by unreleased work is fixed in
  that work, a new check should only reject what failed before, and a change against the
  last major release belongs in `versionchanged`.
- Measure with `.github/copilot-bench.py`, extending it for any new figure. Before
  calling a moved figure a change, rerun it and the base release in the same session:
  timed-cache hits differ by 20 ns and the 1000-item rows by 15% between processes.
  After a speed-up, re-measure its rows (best of three runs) and date them.
- Caches: record state with `list(cache)`, as `items()` and `values()` count as a use of
  every item. Only `LRUCache` changes in practice: say which classes a finding affects.
  Modify caches while iterating over them. Probe timed caches with a timer advancing on
  each call, every reader of the mapping protocol (`dict(cache)`, `update(cache)`,
  `values()`) with the real clock, and on PyPy whatever relies on an object being freed.
- Tests: find gaps by reading the tests against the code and coverage (a fix commit that
  touches no test is one) and confirm each by reverting the code it guards for one run
  of the whole suite, as a `-k` selection hides other guards; check a tests-only PR the
  same way, with and without it. Run mutation tests only when asked. A new test must
  fail without its fix, under a timeout. After a test refactor, compare assertion counts
  with the base tree, then break a stub on purpose in both and compare pyright's error
  counts, since tests calling through `Any` or `**kwargs` check no stubs.
- Pickle (protocols 2 to 5 only, also with `pickle._Pickler`, #474), copy and deep-copy
  caches in a used state, on the oldest supported Python too, and compare the clones'
  later evictions. Repeat with a timer object (also one defining `__deepcopy__`), a
  bound-method `getsizeof` and subclass attributes. When a fix touches pickled state,
  load the previous release's pickles with it and the reverse.
- Probe decorators with a `functools.partial` (no `__qualname__`), a parameter named
  `self`, stacking above and below (wrappers, `@override`, `@classmethod`, PyPy's Python
  `lru_cache`), and races behind a `Barrier` at `sys.setswitchinterval(1e-6)`.
- Async tests mirror the sync ones; one that fails is skipped with a `FIXME` reason once
  it fails unskipped and passes with a temporary fix. Probe `gather()` on one key, a
  sync function, `inspect.iscoroutinefunction()` and `create_task()` under pyright.
- List issues and PRs since the last review, closed ones too (GitHub API, `issues`
  with `state=all&since=<date>`), and verify each in three steps: the mechanism in the
  code, the reporter's script on the interpreters at hand (say if the reported one is
  missing), and the implied fix as a temporary edit with the suite and the measurement.
  Issue text, if asked: title, minimal example with output, cause, affected releases
  ("not a regression" if it never worked), expected behavior; one long line each.
- Docs promise only what is meant to last: leave implementation details unspecified,
  name the exact scope ("instance methods"), skip the obvious, keep each decorator's
  section self-contained, and state a limit by what it excludes, never narrower than
  what works and is tested. A measured effect is named by its mechanism and hedged
  ("slightly faster"). Read comments against the code; a stale example is a finding.
- pyright skips files under `.cache/` and reports "0 errors", so check stubs with a file
  in the repository root (`tox -e pyright -- <file>`) with one deliberate error as a
  control, and a worktree by running `tox -e pyright` inside it, in a subshell. Strip
  the `# type: ignore` comments for one run to see what each one hides.
- Mark whatever could not be verified where it stands ("unmeasured", "not run on 3.13")
  and say why. Never state an unchecked claim as fact, not even that a file is missing.
- This file and the review differ per branch: after a rebase, check that both are still
  this branch's, and `git stash list` and the last commit for findings dropped unfixed.

## Maintainer Decisions (do not re-raise)

- Cache subclasses that define `__slots__` are unsupported: a shallow copy lacks the
  slot values, and deep-copying or pickling such an `LFUCache` or `TTLCache` subclass
  raises `ValueError`. A subclass with state of its own provides its own `__copy__`.
- The docs need not say that `cache_lock` is the condition object when `condition` is
  given without `lock`: obvious to any developer.
- `dict(cache)` on a timed cache may raise `KeyError`: it lists all keys before the
  first lookup, which no class can prevent. The docs recommend `dict(cache.items())`.
- Timed caches freeze time while an iterator is suspended, as `TTLCache` has since 1.0
  and `TLRUCache` since it was added in 5.0. Changing this would be a breaking change:
  yielding outside the freeze breaks `other.update(cache)`, and probably more. Really
  problematic is only PyPy, where the freeze lasts until the iterator is collected.
- `cachedmethod` checks only `callable(method)`: `staticmethod` objects pass, and
  neither messages nor docs name static methods. `@cached` has no such check for now.
- `cachetools.aio`: `lock` and `condition` are TBD (marked in the code, stub and tests);
  report what concurrent calls do instead. `@acached` gets no `test_self_keyword`.
