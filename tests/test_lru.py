import unittest

from cachetools import LRUCache

from . import CacheTestMixin


class LRUCacheTest(unittest.TestCase, CacheTestMixin[LRUCache]):
    Cache = LRUCache

    def test_lru(self):
        import copy

        cache = LRUCache[int, int](maxsize=2)

        cache[1] = 1
        cache[2] = 2
        cache[3] = 3

        self.assertEqual(len(cache), 2)
        self.assertEqual(cache[2], 2)
        self.assertEqual(cache[3], 3)
        self.assertNotIn(1, cache)

        cache[2]
        # a shallow copy evicts in the same order, on its own
        self.assertEqual((3, 3), copy.copy(cache).popitem())
        cache[4] = 4
        self.assertEqual(len(cache), 2)
        self.assertEqual(cache[2], 2)
        self.assertEqual(cache[4], 4)
        self.assertNotIn(3, cache)

        cache[5] = 5
        self.assertEqual(len(cache), 2)
        self.assertEqual(cache[4], 4)
        self.assertEqual(cache[5], 5)
        self.assertNotIn(2, cache)

    def test_lru_items_values_eviction_order(self):
        # iterating items() or values() retrieves every item in
        # insertion order, so it leaves the cache discarding items
        # in insertion order, whatever was used most recently before
        for view in ("items", "values"):
            with self.subTest(view=view):
                cache = LRUCache[int, int](maxsize=3)

                cache[1] = 10
                cache[2] = 20
                cache[3] = 30
                cache[1]  # 1 is now most recently used

                list(getattr(cache, view)())

                self.assertEqual(
                    [(1, 10), (2, 20), (3, 30)],
                    [cache.popitem() for _ in range(3)],
                )

    def test_lru_update_existing(self):
        cache = LRUCache[int, int | str](maxsize=2)

        cache[1] = 1
        cache[2] = 2
        cache[1] = "updated"
        cache[3] = 3

        self.assertEqual(cache[1], "updated")
        self.assertIn(3, cache)
        self.assertNotIn(2, cache)

    def test_lru_clear(self):
        cache = LRUCache[int, int](maxsize=2)

        cache[1] = 1
        cache[2] = 2
        cache.clear()

        self.assertEqual(0, len(cache))
        self.assertEqual(0, cache.currsize)

        # verify LRU order is reset after clear
        cache[3] = 3
        cache[4] = 4
        cache[3]  # access 3 to make it most recently used
        cache[5] = 5  # should evict 4 (least recently used)

        self.assertEqual(2, len(cache))
        self.assertIn(3, cache)
        self.assertIn(5, cache)
        self.assertNotIn(4, cache)
