"""Asynchronous memoizing decorators."""

# pyright: reportAttributeAccessIssue=false

__all__ = ("acached", "acachedmethod")

from . import CacheInfo, keys


# TBD: The "lock" and "condition" parameters are not supported yet.
# Require to pass "info" as kwargs for now for future extensions.
def acached(cache, key=keys.hashkey, *, info=False):
    """Decorator to wrap a coroutine with a memoizing callable that
    saves results in a cache.

    """
    from ._acached import _wrapper

    if cache is None:
        raise TypeError("cache must not be None")

    def decorator(func):
        make_info = CacheInfo._make_info if info else None
        return _wrapper(func, cache, key, make_info)

    return decorator


# TBD: The "lock" and "condition" parameters are not supported yet.
# Require to pass "info" as kwargs for now for future extensions.
def acachedmethod(cache, key=keys.methodkey, *, info=False):
    """Decorator to wrap an async method with a memoizing callable
    that saves results in a cache.

    """
    from ._acachedmethod import _wrapper

    if not callable(cache):
        raise TypeError("cache must be callable")

    def decorator(method):
        if not callable(method):
            raise TypeError(
                f"Cannot decorate {type(method).__name__!r} object with "
                "@acachedmethod: decorating class methods or properties is "
                "not supported"
            )
        # FIXME: assert method is awaitable?
        make_info = CacheInfo._make_info if info else None
        return _wrapper(method, cache, key, make_info)

    return decorator
