"""Asynchronous function decorator helpers."""

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

__all__ = ()

import functools
import types

from ._decorator import _AsyncBasicMixin, _AsyncInfoMixin

try:
    from inspect import markcoroutinefunction
except ImportError:  # pragma: no cover
    # Python 3.11 only provides the marker checked by
    # asyncio.iscoroutinefunction(), e.g. in unittest.mock.
    def markcoroutinefunction(func):
        from asyncio import coroutines

        func._is_coroutine = coroutines._is_coroutine
        return func


# TODO: How to handle cache stampede issues?
#
# Option 1: Store futures early in the cache, so repeatedly accessing
# the same key while the async function is still executing returns the
# same future.  This seems to be how it's implemented in
# cachetools-async async-lru.
#
# Option 2: Use asyncio.Condition to guard access to a "pending" set
# of keys, similar to how this is implemendted in @cachedmethod.


class _AsyncWrapperBase:
    """Asynchronous wrapper base class providing the public cache attributes."""

    def __init__(self, func, cache, key):
        # Update first, so func.__dict__ cannot override wrapper state,
        # e.g. when stacking decorators.
        functools.update_wrapper(self, func)
        self.cache = cache
        self.cache_key = key
        # Wrappers are objects, not functions, so they have to be marked
        # for inspect.iscoroutinefunction() to return true.
        markcoroutinefunction(self)

    # descriptor, copy and pickle support as for functools.lru_cache (C version)
    def __get__(self, obj, objtype=None):
        return self if obj is None else types.MethodType(self, obj)

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    def __reduce__(self):
        return self.__qualname__

    def __repr__(self):
        return f"<cached {self.__wrapped__!r}>"


class _AsyncBasicWrapper(_AsyncWrapperBase, _AsyncBasicMixin):
    def __init__(self, func, cache, key):
        _AsyncWrapperBase.__init__(self, func, cache, key)
        _AsyncBasicMixin.__init__(self, func)


class _AsyncInfoWrapper(_AsyncWrapperBase, _AsyncInfoMixin):
    def __init__(self, func, cache, key, info):
        _AsyncWrapperBase.__init__(self, func, cache, key)
        _AsyncInfoMixin.__init__(self, func, info)


def _wrapper(func, cache, key, info=None):
    if info is not None:
        wrapper = _AsyncInfoWrapper(func, cache, key, info)
    else:
        wrapper = _AsyncBasicWrapper(func, cache, key)
    return wrapper
