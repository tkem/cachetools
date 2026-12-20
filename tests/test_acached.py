import unittest

import cachetools
import cachetools.aio
import cachetools.keys

from . import SimplifiedTestCaseProtocol

# TBD: The "lock" and "condition" parameters are not supported by the
# asynchronous decorators yet, so their tests are still missing here.


class AsyncDecoratorTestMixin(SimplifiedTestCaseProtocol):
    def cache(self, minsize):
        raise NotImplementedError

    async def func(self, *args, **kwargs):
        if hasattr(self, "count"):
            self.count += 1
        else:
            self.count = 0
        return self.count

    async def error_func(self, *args, **kwargs):
        raise ValueError("test error")

    async def test_decorator(self):
        cache = self.cache(2)
        wrapper = cachetools.aio.acached(cache)(self.func)

        self.assertEqual(len(cache), 0)
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(len(cache), 1)
        self.assertIn(cachetools.keys.hashkey(0), cache)
        self.assertNotIn(cachetools.keys.hashkey(1), cache)
        self.assertNotIn(cachetools.keys.hashkey(1.0), cache)

        self.assertEqual(await wrapper(1), 1)
        self.assertEqual(len(cache), 2)
        self.assertIn(cachetools.keys.hashkey(0), cache)
        self.assertIn(cachetools.keys.hashkey(1), cache)
        self.assertIn(cachetools.keys.hashkey(1.0), cache)

        self.assertEqual(await wrapper(1), 1)
        self.assertEqual(len(cache), 2)

        self.assertEqual(await wrapper(1.0), 1)
        self.assertEqual(len(cache), 2)

        self.assertEqual(await wrapper(1.0), 1)
        self.assertEqual(len(cache), 2)

    async def test_decorator_typed(self):
        cache = self.cache(3)
        key = cachetools.keys.typedkey
        wrapper = cachetools.aio.acached(cache, key=key)(self.func)

        self.assertEqual(len(cache), 0)
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(len(cache), 1)
        self.assertIn(cachetools.keys.typedkey(0), cache)
        self.assertNotIn(cachetools.keys.typedkey(1), cache)
        self.assertNotIn(cachetools.keys.typedkey(1.0), cache)

        self.assertEqual(await wrapper(1), 1)
        self.assertEqual(len(cache), 2)
        self.assertIn(cachetools.keys.typedkey(0), cache)
        self.assertIn(cachetools.keys.typedkey(1), cache)
        self.assertNotIn(cachetools.keys.typedkey(1.0), cache)

        self.assertEqual(await wrapper(1), 1)
        self.assertEqual(len(cache), 2)

        self.assertEqual(await wrapper(1.0), 2)
        self.assertEqual(len(cache), 3)
        self.assertIn(cachetools.keys.typedkey(0), cache)
        self.assertIn(cachetools.keys.typedkey(1), cache)
        self.assertIn(cachetools.keys.typedkey(1.0), cache)

        self.assertEqual(await wrapper(1.0), 2)
        self.assertEqual(len(cache), 3)

    async def test_decorator_wrapped(self):
        cache = self.cache(2)
        wrapper = cachetools.aio.acached(cache)(self.func)

        self.assertEqual(wrapper.__wrapped__, self.func)
        self.assertEqual(wrapper.__name__, "func")
        self.assertEqual(wrapper.__qualname__, "AsyncDecoratorTestMixin.func")

        self.assertEqual(len(cache), 0)
        self.assertEqual(await wrapper.__wrapped__(0), 0)
        self.assertEqual(len(cache), 0)
        self.assertEqual(await wrapper(0), 1)
        self.assertEqual(len(cache), 1)
        self.assertEqual(await wrapper(0), 1)
        self.assertEqual(len(cache), 1)

    async def test_decorator_attributes(self):
        cache = self.cache(2)
        wrapper = cachetools.aio.acached(cache)(self.func)

        self.assertIs(wrapper.cache, cache)
        self.assertIs(wrapper.cache_key, cachetools.keys.hashkey)
        self.assertFalse(hasattr(wrapper, "cache_info"))

    @unittest.skip("FIXME: wrappers are functions without a repr of their own")
    async def test_decorator_repr(self):
        for info in (False, True):
            wrapper = cachetools.aio.acached(self.cache(2), info=info)(self.func)
            self.assertEqual(repr(wrapper), f"<cached {self.func!r}>")

    async def test_decorator_clear(self):
        cache = self.cache(2)
        wrapper = cachetools.aio.acached(cache)(self.func)
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(len(cache), 1)
        wrapper.cache_clear()
        self.assertEqual(len(cache), 0)


class AsyncCacheTest(unittest.IsolatedAsyncioTestCase, AsyncDecoratorTestMixin):
    def cache(self, minsize):
        return cachetools.Cache(maxsize=minsize)

    async def test_decorator_info(self):
        cache = self.cache(2)
        wrapper = cachetools.aio.acached(cache, info=True)(self.func)
        self.assertEqual(wrapper.cache_info(), (0, 0, 2, 0))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (0, 1, 2, 1))
        self.assertEqual(await wrapper(1), 1)
        self.assertEqual(wrapper.cache_info(), (0, 2, 2, 2))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (1, 2, 2, 2))
        wrapper.cache_clear()
        self.assertEqual(len(cache), 0)
        self.assertEqual(wrapper.cache_info(), (0, 0, 2, 0))

    @unittest.skip("FIXME: the inner wrapper's attributes override the outer ones")
    async def test_stacked_decorators(self):
        inner_cache = self.cache(2)
        outer_cache = self.cache(2)
        inner_wrapper = cachetools.aio.acached(inner_cache, info=True)(self.func)
        outer_wrapper = cachetools.aio.acached(outer_cache, info=True)(inner_wrapper)
        self.assertIs(outer_wrapper.__wrapped__, inner_wrapper)
        self.assertIs(outer_wrapper.cache, outer_cache)
        self.assertEqual(await outer_wrapper(0), 0)
        self.assertEqual(await outer_wrapper(0), 0)
        self.assertEqual(outer_wrapper.cache_info(), (1, 1, 2, 1))
        self.assertEqual(inner_wrapper.cache_info(), (0, 1, 2, 1))
        outer_wrapper.cache_clear()
        self.assertEqual(len(outer_cache), 0)
        self.assertEqual(len(inner_cache), 1)

    async def test_zero_size_cache_decorator(self):
        cache = self.cache(0)
        wrapper = cachetools.aio.acached(cache)(self.func)

        self.assertEqual(len(cache), 0)
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(len(cache), 0)

    async def test_zero_size_cache_decorator_info(self):
        cache = self.cache(0)
        wrapper = cachetools.aio.acached(cache, info=True)(self.func)

        self.assertEqual(wrapper.cache_info(), (0, 0, 0, 0))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (0, 1, 0, 0))

    async def test_decorator_method(self):
        """Though it is not encouraged, like functools.lru_cache, the
        @acached decorator may be used on methods, too.

        """

        cache = self.cache(2)

        class Cached:
            @cachetools.aio.acached(cache, key=cachetools.keys.methodkey)
            async def get(self, value: int) -> int:
                return value

            @cachetools.aio.acached(
                self.cache(2), key=cachetools.keys.methodkey, info=True
            )
            async def get_info(self, value):
                return value

            @staticmethod
            @cachetools.aio.acached(self.cache(2))
            async def get_static(value: int) -> int:
                return value

        cached = Cached()
        self.assertEqual(await cached.get(1), 1)
        self.assertEqual(await Cached.get(cached, 1), 1)
        self.assertEqual(len(cache), 1)
        cached.get.cache_clear()
        self.assertEqual(len(cache), 0)

        self.assertEqual(await cached.get_info(1), 1)
        self.assertEqual(await cached.get_info(1), 1)
        self.assertEqual(await Cached.get_info(cached, 1), 1)
        self.assertEqual(cached.get_info.cache_info(), (2, 1, 2, 1))
        self.assertEqual(Cached.get_info.cache_info(), (2, 1, 2, 1))
        cached.get_info.cache_clear()
        self.assertEqual(cached.get_info.cache_info(), (0, 0, 2, 0))
        self.assertEqual(Cached.get_info.cache_info(), (0, 0, 2, 0))

        self.assertEqual(await cached.get_static(1), 1)
        self.assertEqual(await Cached.get_static(1), 1)

    async def test_autospec(self):
        import unittest.mock

        class Cached:
            @cachetools.aio.acached(self.cache(2))
            async def get(self, value):
                return value

        mock = unittest.mock.create_autospec(Cached, instance=True)
        mock.get.return_value = 42
        self.assertEqual(await mock.get(1), 42)
        mock.get.assert_called_with(1)
        self.assertEqual(await mock.get(value=1), 42)
        mock.get.assert_called_with(value=1)


class AsyncDictTest(unittest.IsolatedAsyncioTestCase, AsyncDecoratorTestMixin):
    def cache(self, minsize):
        return {}

    async def test_decorator_info(self):
        cache = self.cache(2)
        wrapper = cachetools.aio.acached(cache, info=True)(self.func)
        self.assertEqual(wrapper.cache_info(), (0, 0, None, 0))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (0, 1, None, 1))
        self.assertEqual(await wrapper(1), 1)
        self.assertEqual(wrapper.cache_info(), (0, 2, None, 2))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (1, 2, None, 2))
        wrapper.cache_clear()
        self.assertEqual(len(cache), 0)
        self.assertEqual(wrapper.cache_info(), (0, 0, None, 0))


class AsyncCustomCacheTest(unittest.IsolatedAsyncioTestCase, AsyncDecoratorTestMixin):
    class CustomCache:
        """Duck-typed cache that is not a `collections.abc.Mapping` instance."""

        def __init__(self):
            self.__data = {}

        def __contains__(self, key):
            return key in self.__data

        def __getitem__(self, key):
            return self.__data[key]

        def __setitem__(self, key, value):
            self.__data[key] = value

        def __len__(self):
            return len(self.__data)

        def setdefault(self, key, value=None):
            return self.__data.setdefault(key, value)

        def clear(self):
            self.__data.clear()

    def cache(self, minsize):
        return self.CustomCache()

    async def test_decorator_info(self):
        cache = self.cache(2)
        wrapper = cachetools.aio.acached(cache, info=True)(self.func)  # type: ignore
        self.assertEqual(wrapper.cache_info(), (0, 0, None, 0))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (0, 1, None, 1))
        self.assertEqual(await wrapper(1), 1)
        self.assertEqual(wrapper.cache_info(), (0, 2, None, 2))
        self.assertEqual(await wrapper(0), 0)
        self.assertEqual(wrapper.cache_info(), (1, 2, None, 2))
        wrapper.cache_clear()
        self.assertEqual(len(cache), 0)
        self.assertEqual(wrapper.cache_info(), (0, 0, None, 0))


class AsyncInvalidCacheTest(unittest.IsolatedAsyncioTestCase):
    async def func(self, *args, **kwargs):
        return args + tuple(kwargs.items())

    async def test_decorator(self):
        # passing cache=None is no longer supported since v8.0.0
        with self.assertRaisesRegex(TypeError, "None"):
            cachetools.aio.acached(None)  # type: ignore

    async def test_decorator_info(self):
        # passing cache=None is no longer supported since v8.0.0
        with self.assertRaisesRegex(TypeError, "None"):
            cachetools.aio.acached(None, info=True)  # type: ignore

    async def test_decorator_info_no_len(self):
        # caches that are not Cache instances must support len() with info=True
        class NoLenCache:
            def __init__(self):
                self.data = {}

            def __getitem__(self, key):
                return self.data[key]

            def __setitem__(self, key, value):
                self.data[key] = value

            def clear(self):
                self.data.clear()

        cache = NoLenCache()
        wrapper = cachetools.aio.acached(cache, info=True)(self.func)  # type: ignore
        self.assertEqual(await wrapper(0), (0,))
        self.assertEqual(await wrapper(0), (0,))
        self.assertEqual(cache.data, {(0,): (0,)})
        with self.assertRaisesRegex(TypeError, "len"):
            wrapper.cache_info()
        wrapper.cache_clear()
        self.assertEqual(cache.data, {})


class AsyncPickleTest(unittest.IsolatedAsyncioTestCase):
    # wrappers are pickled by qualified name, so they must be reachable
    # via attribute lookup from module level

    @staticmethod
    @cachetools.aio.acached(cachetools.LRUCache(maxsize=2), info=True)
    async def pickled_func(n):
        return n

    @staticmethod
    async def parse_int(value, base=10):
        return int(value, base)

    class Pickled:
        @cachetools.aio.acached(cachetools.LRUCache(maxsize=2))
        async def method(self, n):
            return n

    async def test_pickle(self):
        import pickle

        func = self.pickled_func
        self.assertIs(pickle.loads(pickle.dumps(func)), func)

    async def test_pickle_method(self):
        import pickle

        method = self.Pickled.method
        self.assertIs(pickle.loads(pickle.dumps(method)), method)

    async def test_copy(self):
        import copy

        func = self.pickled_func
        self.assertIs(copy.copy(func), func)
        self.assertIs(copy.deepcopy(func), func)

    async def test_copy_partial(self):
        import copy
        import functools

        # a partial object has no __qualname__ to be copied by reference with
        partial = functools.partial(self.parse_int, base=2)
        func = cachetools.aio.acached(cachetools.LRUCache(maxsize=2))(partial)
        self.assertIs(copy.copy(func), func)
        self.assertIs(copy.deepcopy(func), func)
        self.assertEqual(await func("101"), 5)
