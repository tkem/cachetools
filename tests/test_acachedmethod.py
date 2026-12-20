import unittest
from collections.abc import Callable

from cachetools import Cache, keys
from cachetools.aio import acachedmethod

from . import SimplifiedTestCaseProtocol

# TBD: The "lock" and "condition" parameters are not supported by the
# asynchronous decorators yet, so their tests are still missing here.


class Cached:
    def __init__(self, cache, count=0):
        self.cache = cache
        self.count = count

    async def __get(self, _value):
        result = self.count
        self.count += 1
        return result

    @acachedmethod(lambda self: self.cache)
    async def get(self, value):
        """docstring"""

        return await self.__get(value)

    @acachedmethod(lambda self: self.cache, key=keys.typedmethodkey)
    async def get_typed(self, value):
        return await self.__get(value)

    @acachedmethod(lambda self: self.cache, info=True)
    async def get_info(self, value):
        return await self.__get(value)

    get_aliased = acachedmethod(lambda self: self.cache)(__get)


class CachedChild(Cached):
    def __init__(self, cache, child_cache):
        super().__init__(cache)
        self.child_cache = child_cache

    @acachedmethod(lambda self: self.child_cache, info=True)
    async def get_info(self, value):
        return await super().get_info(value) + 1


class Unhashable(Cached):
    # https://github.com/tkem/cachetools/issues/107
    def __hash__(self):
        raise TypeError("unhashable type")


class AsyncMethodDecoratorTestMixin(SimplifiedTestCaseProtocol):
    def cache(self, _minsize, **_kwargs):
        raise NotImplementedError

    async def test_decorator(self):
        cached = Cached(self.cache(2))

        self.assertEqual(await cached.get(0), 0)
        self.assertEqual(await cached.get(1), 1)
        self.assertEqual(await cached.get(1), 1)
        self.assertEqual(await cached.get(1.0), 1)
        self.assertEqual(await cached.get(1.0), 1)

        cached.cache.clear()
        self.assertEqual(await cached.get(1), 2)

    async def test_decorator_typed(self):
        cached = Cached(self.cache(3))

        self.assertEqual(await cached.get_typed(0), 0)
        self.assertEqual(await cached.get_typed(1), 1)
        self.assertEqual(await cached.get_typed(1), 1)
        self.assertEqual(await cached.get_typed(1.0), 2)
        self.assertEqual(await cached.get_typed(1.0), 2)
        self.assertEqual(await cached.get_typed(0.0), 3)

    async def test_decorator_unhashable(self):
        cached = Unhashable(self.cache(2))

        self.assertEqual(await cached.get(0), 0)
        self.assertEqual(await cached.get(1), 1)
        self.assertEqual(await cached.get(1), 1)
        self.assertEqual(await cached.get(1.0), 1)
        self.assertEqual(await cached.get(1.0), 1)

        cached.cache.clear()
        self.assertEqual(await cached.get(1), 2)

    async def test_decorator_info(self):
        cache = self.cache(2)
        cached = Cached(cache)
        wrapper = cached.get_info

        maxsize = cache.maxsize if isinstance(cache, Cache) else None

        self.assertEqual(wrapper.cache_info(), (0, 0, maxsize, 0))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (0, 1, maxsize, 1))
        self.assertEqual(await wrapper(1), 1)
        self.assertEqual(wrapper.cache_info(), (0, 2, maxsize, 2))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (1, 2, maxsize, 2))
        wrapper.cache_clear()
        self.assertEqual(len(cache), 0)
        self.assertEqual(wrapper.cache_info(), (0, 0, maxsize, 0))
        self.assertEqual(await wrapper(0), 2)
        self.assertEqual(wrapper.cache_info(), (0, 1, maxsize, 1))
        self.assertEqual(await wrapper(0), 2)
        self.assertEqual(wrapper.cache_info(), (1, 1, maxsize, 1))

        # assert hits/misses are counted per instance
        cached = Cached(self.cache(2))
        self.assertEqual(await cached.get_info(0), 0)
        self.assertEqual(cached.get_info.cache_info(), (0, 1, maxsize, 1))

    async def test_decorator_wrapped(self):
        cache = self.cache(2)
        cached = Cached(cache)

        self.assertEqual(len(cache), 0)
        self.assertEqual(await cached.get.__wrapped__(cached, 0), 0)
        self.assertEqual(cached.get.__name__, "get")
        self.assertEqual(cached.get.__qualname__, "Cached.get")
        self.assertEqual((cached.get.__doc__ or "").strip(), "docstring")
        self.assertEqual(len(cache), 0)
        self.assertEqual(await cached.get(0), 1)
        self.assertEqual(len(cache), 1)
        self.assertEqual(await cached.get(0), 1)
        self.assertEqual(len(cache), 1)

    async def test_decorator_attributes(self):
        cache = self.cache(2)
        cached = Cached(cache)

        self.assertIs(cached.get.cache, cache)
        self.assertEqual(cached.get.cache_key(42), keys.methodkey(cached, 42))
        self.assertFalse(hasattr(cached.get, "cache_info"))

        self.assertIs(cached.get_info.cache, cache)
        self.assertEqual(cached.get_info.cache_key(42), keys.methodkey(cached, 42))
        self.assertTrue(hasattr(cached.get_info, "cache_info"))

    @unittest.skip("FIXME: instance wrappers have no repr of their own")
    async def test_decorator_repr(self):
        cached = Cached(self.cache(2))
        obj = object.__repr__(cached)
        wrapped = Cached.get.__wrapped__
        self.assertEqual(repr(cached.get), f"<cachedmethod {wrapped!r} of {obj}>")
        self.assertEqual(repr(Cached.get), f"<cachedmethod {wrapped!r}>")
        wrapped = Cached.get_info.__wrapped__
        self.assertEqual(repr(cached.get_info), f"<cachedmethod {wrapped!r} of {obj}>")
        self.assertEqual(repr(Cached.get_info), f"<cachedmethod {wrapped!r}>")

    async def test_decorator_clear(self):
        cache = self.cache(2)
        cached = Cached(cache)

        self.assertEqual(await cached.get(0), 0)
        self.assertEqual(len(cache), 1)
        cached.get.cache_clear()
        self.assertEqual(len(cache), 0)

    async def test_decorator_pickle(self):
        import pickle

        cache = self.cache(3)
        cached = Cached(cache)
        self.assertEqual(len(cache), 0)

        unpickled = pickle.loads(pickle.dumps(cached))
        self.assertEqual(len(unpickled.get.cache), 0)
        self.assertEqual(len(cache), 0)
        self.assertEqual(await unpickled.get(0), 0)
        self.assertEqual(len(unpickled.get.cache), 1)
        self.assertEqual(len(cache), 0)
        self.assertEqual(await unpickled.get(1), 1)
        self.assertEqual(len(unpickled.get.cache), 2)
        self.assertEqual(len(cache), 0)

        self.assertEqual(len(cache), 0)
        self.assertEqual(await cached.get(0), 0)
        self.assertEqual(len(cache), 1)

        unpickled = pickle.loads(pickle.dumps(cached))
        self.assertEqual(len(unpickled.get.cache), 1)
        self.assertEqual(len(cache), 1)
        self.assertEqual(await unpickled.get(0), 0)
        self.assertEqual(len(unpickled.get.cache), 1)
        self.assertEqual(len(cache), 1)
        self.assertEqual(await unpickled.get(1), 1)
        self.assertEqual(len(unpickled.get.cache), 2)
        self.assertEqual(len(cache), 1)

    async def test_decorator_pickle_info(self):
        import pickle

        cache = self.cache(3)
        cached = Cached(cache)
        maxsize = cache.maxsize if isinstance(cache, Cache) else None
        self.assertEqual(len(cache), 0)

        # hits and misses will be reset when unpickling - since these
        # are primarily used for debugging/tuning, this is probably OK
        unpickled = pickle.loads(pickle.dumps(cached))
        self.assertEqual(unpickled.get_info.cache_info(), (0, 0, maxsize, 0))
        self.assertEqual(await unpickled.get_info(0), 0)
        self.assertEqual(unpickled.get_info.cache_info(), (0, 1, maxsize, 1))
        self.assertEqual(await unpickled.get_info(1), 1)
        self.assertEqual(unpickled.get_info.cache_info(), (0, 2, maxsize, 2))
        self.assertEqual(len(cache), 0)

        self.assertEqual(await cached.get_info(0), 0)
        self.assertEqual(len(cache), 1)

        unpickled = pickle.loads(pickle.dumps(cached))
        self.assertEqual(unpickled.get_info.cache_info(), (0, 0, maxsize, 1))
        self.assertEqual(await unpickled.get_info(0), 0)
        self.assertEqual(unpickled.get_info.cache_info(), (1, 0, maxsize, 1))
        self.assertEqual(await unpickled.get_info(1), 1)
        self.assertEqual(unpickled.get_info.cache_info(), (1, 1, maxsize, 2))
        self.assertEqual(await unpickled.get_info(0), 0)
        self.assertEqual(unpickled.get_info.cache_info(), (2, 1, maxsize, 2))
        self.assertEqual(len(cache), 1)

    async def test_decorator_pickle_super(self):
        import pickle

        await self._test_copy_super(lambda obj: pickle.loads(pickle.dumps(obj)))

    async def test_decorator_deepcopy_super(self):
        import copy

        await self._test_copy_super(copy.deepcopy)

    async def _test_copy_super(self, copyfunc: Callable[[CachedChild], CachedChild]):
        base_cache = self.cache(3)
        maxsize = base_cache.maxsize if isinstance(base_cache, Cache) else None
        cached = CachedChild(base_cache, self.cache(3))
        self.assertEqual(await cached.get_info(0), 1)

        copied = copyfunc(cached)
        child = copied.get_info
        base = super(CachedChild, copied).get_info
        self.assertIsNot(base, child)
        self.assertIs(base, super(CachedChild, copied).get_info)
        self.assertIs(child.cache, copied.child_cache)
        self.assertIs(base.cache, copied.cache)
        self.assertEqual(len(vars(copied)["__cachetools_cachedmethods"]), 1)
        # hits and misses are reset
        self.assertEqual(child.cache_info(), (0, 0, maxsize, 1))
        self.assertEqual(base.cache_info(), (0, 0, maxsize, 1))

        self.assertEqual(await copied.get_info(0), 1)
        self.assertEqual(child.cache_info(), (1, 0, maxsize, 1))
        self.assertEqual(base.cache_info(), (0, 0, maxsize, 1))
        self.assertEqual(await copied.get_info(1), 2)
        self.assertEqual(child.cache_info(), (1, 1, maxsize, 2))
        self.assertEqual(base.cache_info(), (0, 1, maxsize, 2))
        self.assertEqual(len(vars(copied)["__cachetools_cachedmethods"]), 1)
        self.assertEqual(len(base_cache), 1)

    async def test_decorator_pickle_aliased(self):
        import pickle

        cache = self.cache(3)
        cached = Cached(cache)
        self.assertEqual(len(cache), 0)

        self.assertEqual(await cached.get_aliased(0), 0)
        self.assertEqual(len(cache), 1)

        unpickled = pickle.loads(pickle.dumps(cached))
        self.assertEqual(len(unpickled.get_aliased.cache), 1)
        self.assertEqual(await unpickled.get_aliased(0), 0)
        self.assertEqual(len(unpickled.get_aliased.cache), 1)
        self.assertEqual(len(cache), 1)

    async def test_decorator_slots(self):

        class Slots:
            __slots__ = ("cache",)

            def __init__(self, cache):
                self.cache = cache

            @acachedmethod(lambda self: self.cache)
            async def get(self, value):
                return value

            @acachedmethod(lambda self: self.cache, info=True)
            async def get_info(self, value):
                return value

        class SlotsChild(Slots):
            __slots__ = ()

            async def get(self, value):  # type: ignore
                return await super().get(value)

            async def get_info(self, value):  # type: ignore
                return await super().get_info(value)

        cache = self.cache(2)
        cached = Slots(cache)

        with self.assertRaisesRegex(TypeError, "No '__dict__' attribute"):
            await cached.get_info(42)

        with self.assertRaisesRegex(TypeError, "No '__dict__' attribute"):
            await cached.get(0)

        child = SlotsChild(cache)

        with self.assertRaisesRegex(TypeError, "No '__dict__' attribute"):
            await child.get_info(42)

        with self.assertRaisesRegex(TypeError, "No '__dict__' attribute"):
            await child.get(0)

        self.assertEqual(len(cache), 0)

    async def test_decorator_immutable_dict(self):

        class ReadOnlyDict(dict):
            def __setitem__(self, _key, _value):
                raise TypeError("Modification not supported")

            def setdefault(self, _key, _value=None):
                raise TypeError("Modification not supported")

        class Immutable:
            def __init__(self, cache):
                self.cache = cache
                self.__dict__ = ReadOnlyDict(self.__dict__)

            @acachedmethod(lambda self: self.cache)
            async def get(self, value):
                return value

            @acachedmethod(lambda self: self.cache, info=True)
            async def get_info(self, value):
                return value

        class ImmutableChild(Immutable):
            async def get(self, value):  # type: ignore
                return await super().get(value)

            async def get_info(self, value):  # type: ignore
                return await super().get_info(value)

        cache = self.cache(2)
        cached = Immutable(cache)

        with self.assertRaisesRegex(TypeError, "does not support item assignment"):
            await cached.get_info(42)

        with self.assertRaisesRegex(TypeError, "does not support item assignment"):
            await cached.get(0)

        child = ImmutableChild(cache)

        with self.assertRaisesRegex(TypeError, "does not support item assignment"):
            await child.get_info(42)

        with self.assertRaisesRegex(TypeError, "does not support item assignment"):
            await child.get(0)

        self.assertEqual(len(cache), 0)

    async def test_decorator_wrapper_error(self):
        # a non-callable key makes Wrapper.__init__ raise TypeError
        class Cached:
            def __init__(self, cache):
                self.cache = cache

            @acachedmethod(lambda self: self.cache, key=None)  # type: ignore
            async def get(self, value):
                return value

            @acachedmethod(lambda self: self.cache, key=None, info=True)  # type: ignore
            async def get_info(self, value):
                return value

        class CachedChild(Cached):
            async def get(self, value):  # type: ignore
                return await super().get(value)

            async def get_info(self, value):
                return await super().get_info(value)

        cached = CachedChild(self.cache(2))
        with self.assertRaisesRegex(TypeError, "must be callable"):
            await cached.get(0)
        with self.assertRaisesRegex(TypeError, "must be callable"):
            await cached.get_info(0)

    async def test_decorator_different_names(self):
        # RuntimeError for Python < 3.12, TypeError otherwise
        with self.assertRaisesRegex(Exception, "bar"):

            class Cached:
                @acachedmethod(lambda _: self.cache(2))
                async def foo(_self):
                    pass

                bar = foo

    async def test_decorator_same_name(self):
        # assigning to a second owner under the same name is accepted
        class Other(Cached):
            get = Cached.__dict__["get"]

        other = Other(self.cache(2))

        self.assertEqual(await other.get(0), 0)
        self.assertEqual(await other.get(0), 0)
        self.assertEqual(await other.get(1), 1)

    async def test_decorator_no_set_name(self):
        class Cached:
            async def foo(_self):
                pass

        Cached.bar = acachedmethod(lambda _: self.cache(2))(Cached.foo)  # type: ignore
        Cached.baz = acachedmethod(lambda _: self.cache(2), info=True)(Cached.foo)  # type: ignore

        cached = Cached()

        with self.assertRaises(TypeError):
            await cached.bar()  # type: ignore

        with self.assertRaises(TypeError):
            await cached.baz()  # type: ignore


class AsyncCacheMethodTest(
    unittest.IsolatedAsyncioTestCase, AsyncMethodDecoratorTestMixin
):
    def cache(self, minsize, **kwargs):
        return Cache(maxsize=minsize, **kwargs)

    async def test_nospace(self):
        cached = Cached(self.cache(0))

        self.assertEqual(await cached.get(0), 0)
        self.assertEqual(await cached.get(1), 1)
        self.assertEqual(await cached.get(1), 2)
        self.assertEqual(await cached.get(1.0), 3)
        self.assertEqual(await cached.get(1.0), 4)

        self.assertEqual(await cached.get_typed(0), 5)
        self.assertEqual(await cached.get_typed(1), 6)
        self.assertEqual(await cached.get_typed(1.0), 7)

        self.assertEqual(await cached.get_info(0), 8)
        self.assertEqual(await cached.get_info(1), 9)
        self.assertEqual(await cached.get_info(1.0), 10)

    async def test_shared_cache(self):
        cache = self.cache(2)
        cached1 = Cached(cache)
        cached2 = Cached(cache)

        self.assertEqual(cached1.get_info.cache_info(), (0, 0, 2, 0))
        self.assertEqual(cached2.get_info.cache_info(), (0, 0, 2, 0))

        # hits/misses are counted by instance
        self.assertEqual(await cached1.get_info(0), 0)
        self.assertEqual(cached1.get_info.cache_info(), (0, 1, 2, 1))
        self.assertEqual(cached2.get_info.cache_info(), (0, 0, 2, 1))

        # default methodkey discards "self", so results will be shared
        # across instances
        self.assertEqual(await cached2.get_info(0), 0)
        self.assertEqual(cached1.get_info.cache_info(), (0, 1, 2, 1))
        self.assertEqual(cached2.get_info.cache_info(), (1, 0, 2, 1))
        self.assertEqual(await cached1.get_info(0), 0)
        self.assertEqual(cached1.get_info.cache_info(), (1, 1, 2, 1))
        self.assertEqual(cached2.get_info.cache_info(), (1, 0, 2, 1))
        self.assertEqual(await cached1.get_info(1), 1)
        self.assertEqual(cached1.get_info.cache_info(), (1, 2, 2, 2))
        self.assertEqual(cached2.get_info.cache_info(), (1, 0, 2, 2))
        self.assertEqual(await cached2.get_info(1), 1)
        self.assertEqual(cached1.get_info.cache_info(), (1, 2, 2, 2))
        self.assertEqual(cached2.get_info.cache_info(), (2, 0, 2, 2))

    async def test_value_too_large(self):
        cache = self.cache(1, getsizeof=lambda x: x)
        cached = Cached(cache)
        self.assertEqual(await cached.get(0), 0)
        self.assertIn(0, cache.values())
        self.assertEqual(await cached.get(1), 1)
        self.assertIn(1, cache.values())
        self.assertEqual(await cached.get(2), 2)
        self.assertNotIn(2, cache.values())

    async def test_undecorated_override(self):
        class Child(Cached):
            async def get_info(self, value):  # type: ignore
                return await super().get_info(value) + 1

        cache = self.cache(2)
        cached = Child(cache)
        self.assertEqual(await cached.get_info(0), 1)
        self.assertEqual(await cached.get_info(0), 1)
        self.assertEqual(await super(Child, cached).get_info(0), 0)
        self.assertEqual(await cached.get_info(1), 2)
        self.assertEqual(await super(Child, cached).get_info(1), 1)
        self.assertNotIn("get_info", vars(cached))
        self.assertEqual(super(Child, cached).get_info.cache_info(), (3, 2, 2, 2))

    async def test_decorated_override(self):
        class Child(Cached):
            def __init__(self, base_cache, child_cache):
                super().__init__(base_cache)
                self.child_cache = child_cache

            @acachedmethod(lambda self: self.child_cache, info=True)
            async def get_info(self, value):
                return await super().get_info(value) + 1

        cached = Child(self.cache(2), self.cache(2))
        self.assertEqual(await cached.get_info(0), 1)
        self.assertEqual(await cached.get_info(0), 1)
        self.assertEqual(await super(Child, cached).get_info(0), 0)
        self.assertEqual(await cached.get_info(1), 2)
        self.assertEqual(await super(Child, cached).get_info(1), 1)
        self.assertIn("get_info", vars(cached))
        self.assertEqual(cached.get_info.cache_info(), (1, 2, 2, 2))
        self.assertEqual(super(Child, cached).get_info.cache_info(), (2, 2, 2, 2))
        cached.get_info.cache_clear()
        self.assertEqual(cached.get_info.cache_info(), (0, 0, 2, 0))
        self.assertEqual(super(Child, cached).get_info.cache_info(), (2, 2, 2, 2))
        self.assertEqual(await cached.get_info(0), 1)
        self.assertEqual(cached.get_info.cache_info(), (0, 1, 2, 1))
        self.assertEqual(super(Child, cached).get_info.cache_info(), (3, 2, 2, 2))
        super(Child, cached).get_info.cache_clear()
        self.assertEqual(cached.get_info.cache_info(), (0, 1, 2, 1))
        self.assertEqual(super(Child, cached).get_info.cache_info(), (0, 0, 2, 0))

    async def test_multilevel_override(self):
        class Child(Cached):
            @acachedmethod(lambda self: self.cache, key=keys.typedmethodkey)
            async def get_typed(self, value):
                return await super().get_typed(float(value)) + 1

        class GrandChild(Child):
            @acachedmethod(lambda self: self.cache, key=keys.typedmethodkey, info=True)
            async def get_typed(self, value):
                return await super().get_typed(int(value)) + 1

        cache = self.cache(5)  # shared cache, but different key types
        cached = GrandChild(cache)
        self.assertEqual(await cached.get_typed("0"), 2)
        self.assertEqual(await cached.get_typed("0"), 2)
        self.assertEqual(cached.get_typed.cache_info(), (1, 1, 5, 3))
        self.assertEqual(await super(GrandChild, cached).get_typed(0), 1)
        self.assertEqual(await super(Child, cached).get_typed(0.0), 0)

    async def test_self_keyword(self):
        # https://github.com/tkem/cachetools/issues/451
        class Keyword(Cached):
            @acachedmethod(lambda obj: obj.cache)
            async def get_self(this, *, self):
                return self

        cached = Keyword(self.cache(2))
        self.assertEqual(await cached.get_self(self=1), 1)
        self.assertEqual(await cached.get_self(self=1), 1)
        self.assertEqual(await Keyword.get_self(cached, self=2), 2)
        self.assertIn(keys.methodkey(cached, self=1), cached.cache)
        self.assertEqual(len(cached.cache), 2)


class DictMethodTest(unittest.IsolatedAsyncioTestCase, AsyncMethodDecoratorTestMixin):
    def cache(self, minsize, **_kwargs):
        return {}


class WeakRefMethodTest(unittest.IsolatedAsyncioTestCase):
    async def test_weakref(self):
        import fractions
        import gc
        import weakref

        # at least with Python 3.11, `int` does not support weak references
        # even when subclassed, but Fraction apparently does...
        class Int(fractions.Fraction):
            def __add__(self, other):  # type: ignore
                return Int(fractions.Fraction.__add__(self, other))

        cache = weakref.WeakValueDictionary()
        cached = Cached(cache, count=Int(0))  # type: ignore

        self.assertEqual(await cached.get(0), 0)
        gc.collect()
        self.assertEqual(await cached.get(0), 1)

        ref = await cached.get(1)
        self.assertEqual(ref, 2)
        self.assertEqual(await cached.get(1), 2)
        self.assertEqual(await cached.get(1.0), 2)

        ref = await cached.get_typed(2)
        self.assertEqual(ref, 3)
        self.assertEqual(await cached.get_typed(1), 4)
        self.assertEqual(await cached.get_typed(1.0), 5)

        cached.cache.clear()
        self.assertEqual(await cached.get(1), 6)


class NoneMethodTest(unittest.IsolatedAsyncioTestCase):
    async def test_decorator(self):
        for cache in (None, Cache(2)):
            with self.assertRaisesRegex(TypeError, "callable"):
                acachedmethod(cache)  # type: ignore
            with self.assertRaisesRegex(TypeError, "callable"):
                acachedmethod(cache, info=True)  # type: ignore

    async def test_none(self):
        cached = Cached(None)
        with self.assertRaises(TypeError):
            await cached.get(1)
        self.assertEqual(cached.count, 0)

    async def test_none_info(self):
        cached = Cached(None)
        with self.assertRaises(TypeError):
            await cached.get_info(1)
        with self.assertRaises(TypeError):
            cached.get_info.cache_info()
        self.assertEqual(cached.count, 0)


class UnboundMethodTest(unittest.IsolatedAsyncioTestCase):
    async def test_class_call(self):
        for attr in ("cache", "cache_key"):
            self.assertFalse(hasattr(Cached.get, attr))
        for attr in ("cache_clear", "cache_info"):
            self.assertFalse(hasattr(Cached.get, attr))
        cached = Cached(Cache(2))
        self.assertEqual(await Cached.get(cached, 1), 0)
        self.assertEqual(await cached.get(1), 0)
        self.assertEqual(await Cached.get(cached, 2), 1)
        self.assertEqual(await cached.get(2), 1)
        self.assertEqual(cached.count, 2)
        other = Cached(Cache(2), count=10)
        self.assertEqual(await Cached.get(other, 1), 10)
        self.assertEqual(await cached.get(1), 0)

    async def test_class_call_info(self):
        for attr in ("cache", "cache_key"):
            self.assertFalse(hasattr(Cached.get_info, attr))
        for attr in ("cache_clear", "cache_info"):
            self.assertFalse(hasattr(Cached.get_info, attr))
        cached = Cached(Cache(2))
        self.assertEqual(await Cached.get_info(cached, 1), 0)
        self.assertEqual(await cached.get_info(1), 0)
        self.assertEqual(await Cached.get_info(cached, 2), 1)
        self.assertEqual(await cached.get_info(2), 1)
        self.assertEqual(cached.count, 2)
        self.assertEqual(cached.get_info.cache_info(), (2, 2, 2, 2))
        other = Cached(Cache(2), count=10)
        self.assertEqual(await Cached.get_info(other, 1), 10)
        self.assertEqual(await cached.get_info(1), 0)

    async def test_base_class_call(self):
        cached = Unhashable(Cache(2))
        self.assertEqual(await Cached.get(cached, 1), 0)
        self.assertEqual(await cached.get(1), 0)
        self.assertEqual(cached.count, 1)

    async def test_class_call_without_instance(self):
        cached = Cached(Cache(2))
        with self.assertRaises(TypeError):
            await Cached.get()  # type: ignore
        with self.assertRaises(TypeError):
            await Cached.get(None, cached, 1)  # type: ignore
        with self.assertRaises(TypeError):
            await Cached.get(self=None, value=1)  # type: ignore
        self.assertEqual(cached.count, 0)
        self.assertFalse(cached.cache)

    async def test_class_call_keyword_receiver(self):
        cached = Cached(Cache(2))
        self.assertEqual(await Cached.get(self=cached, value=1), 0)  # type: ignore
        self.assertEqual(await Cached.get(cached, value=1), 0)
        self.assertEqual(await Cached.get(self=cached, value=2), 1)  # type: ignore
        self.assertEqual(cached.count, 2)
        with self.assertRaises(TypeError):
            await Cached.get(value=1)  # type: ignore

        class Named:
            def __init__(self, cache):
                self.cache = cache

            @acachedmethod(lambda this: this.cache)
            async def get(this, value):
                return value

            @acachedmethod(lambda self: self.cache)
            async def get_posonly(self, /, value):
                return value

            @acachedmethod(lambda self: self.cache)  # type: ignore
            async def get_noargs():
                return 42

        named = Named(Cache(2))
        self.assertEqual(await Named.get(this=named, value=1), 1)  # type: ignore
        self.assertEqual(await Named.get(named, value=1), 1)
        with self.assertRaises(TypeError):
            await Named.get(self=named, value=1)  # type: ignore
        with self.assertRaises(TypeError):
            await Named.get_posonly(self=named, value=1)  # type: ignore
        with self.assertRaises(TypeError):
            await Named.get_noargs()  # type: ignore

    async def test_class_access_identity(self):
        self.assertIs(Cached.get, Cached.get)
        self.assertIs(Cached.get_info, Cached.get_info)
        self.assertIs(Unhashable.get, Cached.get)
        self.assertIsNot(Cached.get, Cached.get_info)

    async def test_class_call_after_delete(self):
        class Local:
            def __init__(self, cache):
                self.cache = cache

            @acachedmethod(lambda self: self.cache)
            async def get(self, value):
                return value

        get = Local.get
        local = Local(Cache(2))
        del Local.get
        # the class attribute is gone, so the wrapper is kept as for super()
        self.assertEqual(await get(local, 1), 1)
        self.assertEqual(await get(local, 1), 1)
        self.assertEqual(len(local.cache), 1)

    async def test_wrapped_method(self):
        cached = Cached(Cache(2))
        self.assertIs(Cached.get.__wrapped__, cached.get.__wrapped__)
        self.assertEqual(Cached.get.__name__, "get")
        self.assertEqual(Cached.get.__qualname__, "Cached.get")
        self.assertEqual(await Cached.get.__wrapped__(cached, 1), 0)
        self.assertEqual(await Cached.get.__wrapped__(cached, 1), 1)
        self.assertEqual(len(cached.cache), 0)

    async def test_class_access_pickle(self):
        import pickle

        for proto in range(pickle.HIGHEST_PROTOCOL + 1):
            with self.subTest(proto=proto):
                self.assertIs(pickle.loads(pickle.dumps(Cached.get, proto)), Cached.get)

    async def test_class_access_copy(self):
        import copy

        self.assertIs(copy.copy(Cached.get), Cached.get)
        self.assertIs(copy.deepcopy(Cached.get), Cached.get)

    async def test_class_access_alias(self):
        class Alias(Cached):
            alias = Cached.get

        self.assertIs(Alias.alias, Cached.get)
        cached = Alias(Cache(2))
        self.assertEqual(await cached.alias(1), 0)
        self.assertEqual(await cached.alias(1), 0)
        self.assertIs(cached.alias, cached.get)
        self.assertEqual(len(cached.cache), 1)

    @unittest.skip("FIXME: create_autospec returns AsyncMock for async _functions_")
    async def test_autospec(self):
        import unittest.mock

        mock = unittest.mock.create_autospec(Cached, instance=True)
        mock.get.return_value = 42
        self.assertEqual(await mock.get(1), 42)
        mock.get.assert_called_with(1)
        self.assertEqual(await mock.get(value=1), 42)
        mock.get.assert_called_with(value=1)


class DecoratedMethodTest(unittest.IsolatedAsyncioTestCase):
    class Cached(Cached):
        @classmethod
        @acachedmethod(lambda cls: {})
        async def get_class(cls, value):
            return 42

        @property  # type: ignore
        @acachedmethod(lambda self: {})
        async def value(self):
            return 42

    async def test_classmethod(self):
        cached = self.Cached({})

        with self.assertRaisesRegex(TypeError, "class methods"):
            await cached.get_class(42)

        with self.assertRaisesRegex(TypeError, "class methods"):
            await self.Cached.get_class(42)  # type: ignore

    async def test_property(self):
        cached = self.Cached({})

        with self.assertRaisesRegex(TypeError, "properties"):
            _ = cached.value

    async def test_outer_decorator(self):
        import functools

        def decorator(method):
            @functools.wraps(method)
            async def wrapper(*args, **kwargs):
                return await method(*args, **kwargs)

            return wrapper

        class Decorated(Cached):
            @decorator
            @acachedmethod(lambda self: self.cache)
            async def get_inner(self, value):
                return 42

            @acachedmethod(lambda self: self.cache)
            @decorator
            async def get_outer(self, value):
                return 42

        decorated = Decorated({})
        with self.assertRaisesRegex(TypeError, "outermost decorator"):
            await decorated.get_inner(42)
        self.assertEqual(await decorated.get_outer(42), 42)
        self.assertEqual(decorated.cache, {(42,): 42})

    @unittest.skip("FIXME: the decorated method is not checked to be callable")
    async def test_inner_decorator(self):
        async def method(self, value):
            return 42

        # class methods and properties are not callable
        decorator = acachedmethod(lambda self: self.cache)
        for inner in (classmethod, property):
            with self.subTest(inner=inner), self.assertRaisesRegex(TypeError, "class"):
                decorator(inner(method))  # type: ignore
        with self.assertRaisesRegex(TypeError, "NoneType"):
            decorator(None)  # type: ignore
