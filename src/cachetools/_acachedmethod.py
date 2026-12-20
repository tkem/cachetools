"""Asynchronous method decorator helpers."""

__all__ = ()

import functools

from ._descriptor import _MethodDescriptor

# TODO: How to handle cache stampede issues?
#
# See _acached.py for details.


class _AsyncWrapperBase:
    """Asynchronous wrapper base class providing default
    implementations for properties."""

    def __init__(self, obj, descriptor, method, cache, key):
        self.__wrapped__ = method  # FIXME: silence pyright reportAttributeAccessIssue
        functools.update_wrapper(self, method)
        self._obj = obj  # protected
        self.__descriptor = descriptor
        self.__cache = cache
        self.__key = functools.partial(key, obj)

    async def __call__(self, /, *args, **kwargs):
        raise NotImplementedError()  # pragma: no cover

    def __reduce__(self):
        # Rebuild via the descriptor instead of pickling unpicklable
        # internals, e.g. __wrapped__.  Note that this will also reset
        # the hit and miss counts of *Info* wrappers.
        return (self.__descriptor.__get__, (self._obj,))

    def cache_clear(self):
        raise NotImplementedError()  # pragma: no cover

    @property
    def cache(self):
        return self.__cache(self._obj)

    @property
    def cache_key(self):
        return self.__key  # self._obj passed via functools.partial


class _AsyncWrapper(_AsyncWrapperBase):
    async def __call__(self, /, *args, **kwargs):
        cache = self.cache
        key = self.cache_key(*args, **kwargs)
        try:
            return cache[key]
        except KeyError:
            pass  # key not found
        val = await self.__wrapped__(self._obj, *args, **kwargs)
        try:
            cache[key] = val
        except ValueError:
            pass  # value too large
        return val

    def cache_clear(self):
        self.cache.clear()


class _AsyncInfoWrapper(_AsyncWrapperBase):
    def __init__(self, obj, descriptor, method, cache, key, info):
        super().__init__(obj, descriptor, method, cache, key)
        self.__info = info
        self.__hits = self.__misses = 0

    async def __call__(self, /, *args, **kwargs):
        cache = self.cache
        key = self.cache_key(*args, **kwargs)
        try:
            result = cache[key]
            self.__hits += 1
            return result
        except KeyError:
            self.__misses += 1
        val = await self.__wrapped__(self._obj, *args, **kwargs)
        try:
            cache[key] = val
        except ValueError:
            pass  # value too large
        return val

    def cache_clear(self):
        self.cache.clear()
        self.__hits = self.__misses = 0

    def cache_info(self):
        return self.__info(self.cache, self.__hits, self.__misses)


def _wrapper(method, cache, key, info=None):
    if info is not None:
        wrapper = lambda obj, descriptor: _AsyncInfoWrapper(
            obj, descriptor, method, cache, key, info
        )
    else:
        wrapper = lambda obj, descriptor: _AsyncWrapper(
            obj, descriptor, method, cache, key
        )
    descriptor = _MethodDescriptor(wrapper)
    return functools.update_wrapper(descriptor, method)
