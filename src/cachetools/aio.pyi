from collections.abc import Awaitable, Callable, MutableMapping
from typing import (
    Any,
    Concatenate,
    Final,
    Generic,
    Literal,
    ParamSpec,
    TypeVar,
    overload,
    type_check_only,
)

from . import CacheInfo, _cachedmethod_unbound

__all__: Final = ("acached", "acachedmethod")

_P = ParamSpec("_P")
_Q = ParamSpec("_Q")
_R = TypeVar("_R")
_S = TypeVar("_S")
_KT = TypeVar("_KT")

# TBD: The "lock" and "condition" parameters and the "cache_lock" and
# "cache_condition" attributes are not supported yet.

@type_check_only
class _acached_wrapper(Generic[_P, _R]):
    __wrapped__: Callable[_P, Awaitable[_R]]
    __name__: str
    __qualname__: str
    __doc__: str | None
    cache: MutableMapping[Any, Any]
    cache_key: Callable[..., Any] = ...
    @overload  # class access, e.g. Cls.method
    def __get__(
        self, obj: None, objtype: type | None = None
    ) -> _acached_wrapper[_P, _R]: ...
    @overload  # instance access binds the first parameter
    def __get__(
        self: _acached_wrapper[Concatenate[_S, _Q], _R],
        obj: _S,
        objtype: type | None = None,
    ) -> _acached_wrapper[_Q, _R]: ...
    @overload  # fallback, e.g. when wrapped by @staticmethod or @classmethod
    def __get__(
        self, obj: object, objtype: type | None = None
    ) -> _acached_wrapper[_P, _R]: ...
    def __call__(self, /, *args: _P.args, **kwargs: _P.kwargs) -> Awaitable[_R]: ...
    def cache_clear(self) -> None: ...

@type_check_only
class _acached_wrapper_info(_acached_wrapper[_P, _R]):
    @overload
    def __get__(
        self, obj: None, objtype: type | None = None
    ) -> _acached_wrapper_info[_P, _R]: ...
    @overload
    def __get__(
        self: _acached_wrapper_info[Concatenate[_S, _Q], _R],
        obj: _S,
        objtype: type | None = None,
    ) -> _acached_wrapper_info[_Q, _R]: ...
    # Pyright cannot match the self-typed base overload.  Each return type is
    # the _acached_wrapper_info subtype of the corresponding base return type.
    @overload
    def __get__(  # pyright: ignore[reportIncompatibleMethodOverride]
        self, obj: object, objtype: type | None = None
    ) -> _acached_wrapper_info[_P, _R]: ...
    def cache_info(self) -> CacheInfo: ...

@overload
def acached(
    cache: MutableMapping[_KT, Any],
    key: Callable[..., _KT] = ...,
    *,
    info: Literal[True],
) -> Callable[[Callable[_P, Awaitable[_R]]], _acached_wrapper_info[_P, _R]]: ...
@overload
def acached(
    cache: MutableMapping[_KT, Any],
    key: Callable[..., _KT] = ...,
    *,
    info: Literal[False] = ...,
) -> Callable[[Callable[_P, Awaitable[_R]]], _acached_wrapper[_P, _R]]: ...

@type_check_only
class _acachedmethod_wrapper(Generic[_P, _R]):
    __wrapped__: Callable[Concatenate[Any, _P], Awaitable[_R]]
    __name__: str
    __qualname__: str
    __doc__: str | None
    cache: MutableMapping[Any, Any]
    cache_key: Callable[..., Any] = ...
    def __set_name__(self, owner: type, name: str) -> None: ...
    @overload
    def __get__(
        self, obj: None, objtype: type | None = None
    ) -> _cachedmethod_unbound[_P, Awaitable[_R]]: ...
    @overload
    def __get__(
        self, obj: Any, objtype: type | None = None
    ) -> _acachedmethod_wrapper[_P, _R]: ...
    def __call__(self, /, *args: _P.args, **kwargs: _P.kwargs) -> Awaitable[_R]: ...
    def __reduce__(self) -> tuple[Any, ...]: ...
    def cache_clear(self) -> None: ...

@type_check_only
class _acachedmethod_wrapper_info(_acachedmethod_wrapper[_P, _R]):
    @overload
    def __get__(
        self, obj: None, objtype: type | None = None
    ) -> _cachedmethod_unbound[_P, Awaitable[_R]]: ...
    @overload
    def __get__(
        self, obj: Any, objtype: type | None = None
    ) -> _acachedmethod_wrapper_info[_P, _R]: ...
    def cache_info(self) -> CacheInfo: ...

@overload
def acachedmethod(
    cache: Callable[[Any], MutableMapping[_KT, Any]],
    key: Callable[..., _KT] = ...,
    *,
    info: Literal[True],
) -> Callable[
    [Callable[Concatenate[Any, _P], Awaitable[_R]]], _acachedmethod_wrapper_info[_P, _R]
]: ...
@overload
def acachedmethod(
    cache: Callable[[Any], MutableMapping[_KT, Any]],
    key: Callable[..., _KT] = ...,
    *,
    info: Literal[False] = ...,
) -> Callable[
    [Callable[Concatenate[Any, _P], Awaitable[_R]]], _acachedmethod_wrapper[_P, _R]
]: ...
