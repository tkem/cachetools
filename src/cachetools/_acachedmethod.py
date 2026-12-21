"""Asynchronous method decorator helpers."""

# pyright: reportArgumentType=false, reportAttributeAccessIssue=false

__all__ = ()

import functools
import types

from ._acached import markcoroutinefunction
from ._decorator import _AsyncBasicMixin, _AsyncInfoMixin
from ._descriptor import _MethodDescriptor

# TODO: How to handle cache stampede issues?
#
# See _acached.py for details.


class _AsyncMethodDescriptor(_MethodDescriptor):
    def __set_name__(self, owner, name):
        _MethodDescriptor.__set_name__(self, owner, name)
        # The callable returned on class access is shared by all class
        # accesses, so it is marked once for inspect.iscoroutinefunction().
        markcoroutinefunction(self.__get__(None))


class _AsyncWrapperBase:
    """Asynchronous wrapper base class providing the public cache
    attributes as properties."""

    def __init__(self, obj, descriptor, method, cache, key):
        functools.update_wrapper(self, method)
        self.__obj = obj
        self.__descriptor = descriptor
        self.__cache = cache
        self.cache_key = functools.partial(key, obj)
        # Wrappers are objects, not functions, so they have to be marked
        # for inspect.iscoroutinefunction() to return true.
        markcoroutinefunction(self)

    def __reduce__(self):
        # Rebuild via the descriptor instead of pickling unpicklable
        # internals, e.g. __wrapped__.  Note that this will also reset
        # the hit and miss counts of *Info* wrappers.
        return (self.__descriptor.__get__, (self.__obj,))

    def __repr__(self):
        wrapped = self.__wrapped__
        return f"<cachedmethod {wrapped!r} of {object.__repr__(self.__obj)}>"

    @property
    def cache(self):
        return self.__cache(self.__obj)


class _AsyncBasicWrapper(_AsyncWrapperBase, _AsyncBasicMixin):
    def __init__(self, obj, descriptor, method, cache, key):
        _AsyncWrapperBase.__init__(self, obj, descriptor, method, cache, key)
        _AsyncBasicMixin.__init__(self, types.MethodType(method, obj))


class _AsyncInfoWrapper(_AsyncWrapperBase, _AsyncInfoMixin):
    def __init__(self, obj, descriptor, method, cache, key, info):
        _AsyncWrapperBase.__init__(self, obj, descriptor, method, cache, key)
        _AsyncInfoMixin.__init__(self, types.MethodType(method, obj), info)


def _wrapper(method, cache, key, info=None):
    if info is not None:
        wrapper = lambda obj, descriptor: _AsyncInfoWrapper(
            obj, descriptor, method, cache, key, info
        )
    else:
        wrapper = lambda obj, descriptor: _AsyncBasicWrapper(
            obj, descriptor, method, cache, key
        )
    descriptor = _AsyncMethodDescriptor(wrapper)
    return functools.update_wrapper(descriptor, method)
