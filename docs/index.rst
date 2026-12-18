:tocdepth: 3

*********************************************************************
:mod:`cachetools` --- Extensible memoizing collections and decorators
*********************************************************************

.. module:: cachetools

This module provides various memoizing collections and decorators,
including variants of the Python Standard Library's `@lru_cache`_
function decorator.

For the purpose of this module, a *cache* is a mutable_ mapping_ of a
fixed maximum size.  When the cache is full, i.e. by adding another
item the cache would exceed its maximum size, the cache must choose
which item(s) to discard based on a suitable `cache algorithm`_.

This module provides multiple cache classes based on different cache
algorithms, as well as decorators for easily memoizing function and
method calls.

.. testsetup:: *

   from cachetools import cached, cachedmethod, LRUCache, TLRUCache, TTLCache

   from unittest import mock
   urllib = mock.MagicMock()

   import threading
   import time


Cache implementations
=====================

This module provides several classes implementing caches using
different cache algorithms.  All these classes derive from class
:class:`Cache`, which in turn derives from
:class:`collections.abc.MutableMapping`, and provide
:attr:`~Cache.maxsize` and :attr:`~Cache.currsize` properties to
retrieve the maximum and current
size of the cache.  When a cache is full, :meth:`Cache.__setitem__()`
calls :meth:`self.popitem()` repeatedly until there is enough room for
the item to be added.

In general, a cache's size is the total size of its items' values.
Therefore, :class:`Cache` provides a :meth:`~Cache.getsizeof` method,
which returns the size of a given `value`.  The default implementation
of :meth:`~Cache.getsizeof` returns :const:`1` irrespective of its
argument, making the cache's size equal to the number of its items, or
`len(cache)`.  For convenience, all cache classes accept an optional
named constructor parameter `getsizeof`, which may specify a callable
``getsizeof(value)`` returning a non-negative number as the size of an
item's value.  An item whose size exceeds :attr:`~Cache.maxsize`
cannot be stored, and trying to do so raises :exc:`ValueError`.

The values of a :class:`Cache` are mutable by default, as are e.g. the
values of a :class:`dict`.  It is the user's responsibility to take
care that cached values are not accidentally modified.  This is
especially important when using a custom `getsizeof` function, since
the size of an item's value will only be computed when the item is
inserted into the cache.

.. note::

   Please be aware that all these classes are *not* thread-safe.
   Access to a shared cache from multiple threads must be properly
   synchronized, e.g. by using one of the memoizing decorators with a
   suitable `lock` object.

.. autoclass:: Cache(maxsize, getsizeof=None)
   :members: currsize, getsizeof, maxsize

   This class discards arbitrary items using :meth:`popitem` to make
   space when necessary.  Derived classes may override :meth:`popitem`
   to implement specific caching strategies.  If a subclass has to
   keep track of item access, insertion or deletion, it may
   additionally need to override :meth:`__getitem__`,
   :meth:`__setitem__` and :meth:`__delitem__`.

   .. note::

      Even though :class:`Cache` and the subclasses provided by this
      module can generally be `pickled`_, the byte stream format is an
      implementation detail that *any* release may change, even a
      bugfix release.  Therefore, do not rely on being able to
      unpickle a cache, e.g. one stored in a file or database, with a
      different :mod:`cachetools` version than the one it was pickled
      with.  The obsolete pickle protocols 0 and 1 are not supported.

.. autoclass:: FIFOCache(maxsize, getsizeof=None)
   :members: popitem

   This class evicts items in the order they were added to make space
   when necessary.

   Updating a cache item via :meth:`FIFOCache.__setitem__` will act
   like a re-insertion, i.e. deleting the item followed by an insert,
   and therefore will reset the item's position in the cache.

.. autoclass:: LFUCache(maxsize, getsizeof=None)
   :members: popitem

   This class counts how often an item is retrieved, and discards the
   items used least often to make space when necessary.  In case of a
   tie, the least recently used of these items is discarded.

   Inserting or updating a cache item via :meth:`LFUCache.__setitem__`
   also counts as a use of the item.  An update will increment the
   item's use count.

   .. versionchanged:: 7.3

      Switched to discarding the least recently used item in case of
      a tie.  Previously, an arbitrary item was discarded.

.. autoclass:: LRUCache(maxsize, getsizeof=None)
   :members: popitem

   This class discards the least recently used items first to make
   space when necessary.

   Retrieving an item via :meth:`LRUCache.__getitem__` marks it as
   most recently used, as does inserting or updating it.  Since
   :meth:`items` and :meth:`values` retrieve every item in turn,
   iterating over these views leaves the cache discarding items in
   insertion order.

.. autoclass:: RRCache(maxsize, choice=random.choice, getsizeof=None)
   :members: choice, popitem

   This class randomly selects candidate items and discards them to
   make space when necessary.

   By default, items are selected from the list of cache keys using
   :func:`random.choice`.  The optional argument `choice` may specify
   an alternative function that returns an arbitrary element from a
   non-empty sequence.

.. autoclass:: TTLCache(maxsize, ttl, timer=time.monotonic, getsizeof=None)
   :members: popitem, timer, ttl

   This class associates a time-to-live value with each item.  Items
   that expire because they have exceeded their time-to-live will no
   longer be accessible, and will be removed eventually.  If no
   expired items are there to remove, the least recently used items
   will be discarded first to make space when necessary.

   By default, the time-to-live is specified in seconds and
   :func:`time.monotonic` is used to retrieve the current time.

   .. testcode::

      cache = TTLCache(maxsize=10, ttl=60)

   A custom `timer` function can also be supplied, which does not have
   to return seconds, or even a numeric value.  The expression
   `timer() + ttl` at the time of insertion defines the expiration
   time of a cache item and must be comparable against later results
   of `timer()`, but `ttl` does not necessarily have to be a number,
   either.

   .. testcode::

      from datetime import datetime, timedelta, timezone

      def utcnow():
          # a naive datetime.now() would be subject to DST jumps
          return datetime.now(tz=timezone.utc)

      cache = TTLCache(maxsize=10, ttl=timedelta(hours=12), timer=utcnow)

   The timer should never go backwards.  If it does, an item set
   afterwards expires no earlier than the items set before it, and
   may therefore stay accessible for longer than `ttl`, by up to the
   amount the timer went back.

   To copy the items of a :class:`TTLCache`, use
   ``dict(cache.items())``.  Calling ``dict(cache)`` may raise
   :exc:`KeyError` if an item expires while it is being copied.

   .. method:: expire(time=None)

      Expired items will be removed from a cache lazily, e.g. when
      :meth:`__setitem__` is next called, and therefore may still
      claim memory.  A lookup such as ``cache.get(key)`` treats an expired
      item as missing without removing it.  Reading ``len(cache)`` or
      ``cache.currsize`` removes expired items before reporting the size.
      Calling this method removes all items whose
      time-to-live would have expired by `time`, so garbage collection
      is free to reuse their memory.  If `time` is :const:`None`, this
      removes all items that have expired by the current value
      returned by :attr:`timer`.

      :returns: An iterable of expired `(key, value)` pairs.

.. autoclass:: TLRUCache(maxsize, ttu, timer=time.monotonic, getsizeof=None)
   :members: popitem, timer, ttu

   Similar to :class:`TTLCache`, this class also associates an
   expiration time with each item.  However, for :class:`TLRUCache`
   items, expiration time is calculated by a user-provided time-to-use
   (`ttu`) function, which is passed three arguments at the time of
   insertion: the new item's key and value, as well as the current
   value of `timer()`.

   .. testcode::

      def my_ttu(_key, value, now):
          # assume value.ttu contains the item's time-to-use in seconds
          # note that the _key argument is ignored in this example
          return now + value.ttu

      cache = TLRUCache(maxsize=10, ttu=my_ttu)

   The expression `ttu(key, value, timer())` defines the expiration
   time of a cache item, and must be comparable against later results
   of `timer()`.  As with :class:`TTLCache`, a custom `timer` function
   can be supplied, which does not have to return a numeric value.

   .. testcode::

      from datetime import datetime, timedelta, timezone

      def utcnow():
          # a naive datetime.now() would be subject to DST jumps
          return datetime.now(tz=timezone.utc)

      def datetime_ttu(_key, value, now):
          # assume now to be of type datetime.datetime, and
          # value.hours to contain the item's time-to-use in hours
          return now + timedelta(hours=value.hours)

      cache = TLRUCache(maxsize=10, ttu=datetime_ttu, timer=utcnow)

   Items that expire because they have exceeded their time-to-use will
   no longer be accessible, and will be removed eventually.  If no
   expired items are there to remove, the least recently used items
   will be discarded first to make space when necessary.

   Copying the items of a :class:`TLRUCache` behaves as described for
   :class:`TTLCache`.

   .. method:: expire(time=None)

      Expired items will be removed from a cache lazily, e.g. when
      :meth:`__setitem__` is next called, and therefore may still
      claim memory.  Calling this method removes all items whose
      time-to-use would have expired by `time`, so garbage collection
      is free to reuse their memory.  If `time` is :const:`None`, this
      removes all items that have expired by the current value
      returned by :attr:`timer`.

      :returns: An iterable of expired `(key, value)` pairs.


Extending cache classes
=======================

Sometimes it may be desirable to be notified when cache items are
evicted, i.e. removed from a cache to make room for new items, and
which ones.  Since all cache implementations call :meth:`popitem` to
evict items from the cache, this can be achieved by overriding this
method in a subclass:

.. doctest::

   >>> class MyCache(LRUCache):
   ...     def popitem(self):
   ...         key, value = super().popitem()
   ...         print('Key "%s" evicted with value "%s"' % (key, value))
   ...         return key, value

   >>> c = MyCache(maxsize=2)
   >>> c['a'] = 1
   >>> c['b'] = 2
   >>> c['c'] = 3
   Key "a" evicted with value "1"

With :class:`TTLCache` and :class:`TLRUCache`, items may also be
removed after they expire.  In this case, :meth:`popitem` will *not*
be called, but :meth:`expire` will be called lazily, e.g. from the
next :meth:`__setitem__`, and will return an iterable of the expired
`(key, value)` pairs.  By overriding :meth:`expire`, a subclass will
be able to track expired items:

.. doctest::

   >>> class ExpCache(TTLCache):
   ...     def expire(self, time=None):
   ...         items = super().expire(time)
   ...         print(f"Expired items: {items}")
   ...         return items

   >>> c = ExpCache(maxsize=10, ttl=1.0)
   >>> c['a'] = 1
   Expired items: []
   >>> c['b'] = 2
   Expired items: []
   >>> time.sleep(1.5)
   >>> c['c'] = 3
   Expired items: [('a', 1), ('b', 2)]

Similar to the standard library's :class:`collections.defaultdict`,
subclasses of :class:`Cache` may implement a :meth:`__missing__`
method which is called by :meth:`Cache.__getitem__` if the requested
key is not found:

.. doctest::

   >>> class PepStore(LRUCache):
   ...     def __missing__(self, key):
   ...         """Retrieve text of a Python Enhancement Proposal"""
   ...         url = 'https://peps.python.org/pep-%04d/' % key
   ...         with urllib.request.urlopen(url) as s:
   ...             pep = s.read()
   ...             self[key] = pep  # store text in cache
   ...             return pep

   >>> peps = PepStore(maxsize=4)
   >>> for n in 8, 9, 290, 308, 320, 8, 218, 320, 279, 289, 320:
   ...     pep = peps[n]
   >>> print(sorted(peps.keys()))
   [218, 279, 289, 320]

Note, though, that such a class does not really behave like a *cache*
any more, and will lead to surprising results when used with any of
the memoizing decorators described below.  However, it may be useful
in its own right.

A shallow copy of a cache, e.g. one made with :func:`copy.copy`,
shares any attributes added by a subclass with the original.  A
subclass with mutable state of its own should therefore extend
:meth:`__copy__`:

.. doctest::

   >>> class EvictionLog(LRUCache):
   ...     def __init__(self, maxsize):
   ...         super().__init__(maxsize)
   ...         self.evicted = []
   ...
   ...     def popitem(self):
   ...         key, value = super().popitem()
   ...         self.evicted.append(key)
   ...         return key, value
   ...
   ...     def __copy__(self):
   ...         new = super().__copy__()
   ...         new.evicted = self.evicted.copy()
   ...         return new

   >>> import copy
   >>> c = EvictionLog(maxsize=1)
   >>> c['a'] = 1
   >>> d = copy.copy(c)
   >>> d['b'] = 2
   >>> c.evicted, d.evicted
   ([], ['a'])


Memoizing decorators
====================

The :mod:`cachetools` module provides decorators for memoizing
function and method calls.  This can save time when a function is
often called with the same arguments:

.. doctest::

   >>> @cached(cache={})
   ... def fib(n):
   ...     'Compute the nth number in the Fibonacci sequence'
   ...     return n if n < 2 else fib(n - 1) + fib(n - 2)

   >>> fib(42)
   267914296

.. decorator:: cached(cache, key=cachetools.keys.hashkey, lock=None, condition=None, info=False)

   Decorator to wrap a function with a memoizing callable that saves
   results in a cache.

   The `cache` argument specifies a cache object to store previous
   function arguments and return values.  Note that `cache` need not
   be an instance of the cache implementations provided by the
   :mod:`cachetools` module.  :func:`cached` will work with any
   mutable mapping type, including plain :class:`dict` and
   :class:`weakref.WeakValueDictionary`.

   `key` specifies a function that will be called with the same
   positional and keyword arguments as the wrapped function itself,
   and which has to return a suitable cache key.  Since caches are
   mappings, the object returned by `key` must be hashable.  The
   default is to call :func:`cachetools.keys.hashkey`.

   If `lock` is not :const:`None`, it must specify an object
   implementing the `context manager`_ protocol.  Any access to the
   cache will then be nested in a ``with lock:`` statement.  This can
   be used for synchronizing thread access to the cache by providing a
   :class:`threading.Lock` or :class:`threading.RLock` instance, for
   example.

   .. note::

      The `lock` context manager is used only to guard access to the
      cache object.  The underlying wrapped function will be called
      outside the `with` statement to allow concurrent execution, and
      therefore must be `thread-safe`_ by itself.

   If `condition` is not :const:`None`, it must specify a `condition
   variable`_, i.e. an object providing :meth:`wait()`,
   :meth:`wait_for()`, :meth:`notify()` and :meth:`notify_all()`
   methods as defined by :class:`threading.Condition`.  When one
   thread is computing a result for a cache key, other threads
   calling the same wrapper with that key wait, then check the cache
   again.  If the computing thread calls the wrapper recursively with
   the same key, the recursive call runs uncached and counts as a
   miss when `info=True`.  Only the outermost call can store a result
   for that key.

   .. note::

      Although providing a `lock` alone is generally sufficient to
      make :func:`cached` `thread-safe`_, it may still be subject to
      `cache stampede`_ issues under high load, depending on your
      actual use case.  Providing a `condition` variable will mitigate
      these situations, but will incur a performance penalty.

   If no separate `lock` parameter is provided, `condition` must also
   implement the `context manager`_ protocol, and will also be used to
   guard access to the cache.

   .. note::

      Even though `lock` and `condition` can be passed separately,
      the condition variable must be associated with the lock that
      guards the cache.  In practice, when using
      :class:`threading.Lock` and :class:`threading.Condition`, the
      condition variable must be created with the corresponding lock,
      e.g. ``condition=threading.Condition(lock)``.  An unrelated
      :class:`threading.Condition` will raise :exc:`RuntimeError`.
      On current CPython versions, passing the lock separately this
      way is also slightly faster than providing `condition` alone,
      since acquiring the lock through a :class:`threading.Condition`
      adds Python-level method calls on every cache access.

   The decorator's `cache`, `key`, `lock` and `condition` parameters
   are also available as :attr:`cache`, :attr:`cache_key`,
   :attr:`cache_lock` and :attr:`cache_condition` attributes of the
   memoizing callable.  These can be used for clearing the cache or
   invalidating individual cache items, for example.

   .. testcode::

      # 640K should be enough for anyone...
      @cached(cache=LRUCache(maxsize=640*1024, getsizeof=len), lock=threading.Lock())
      def get_pep(num):
          'Retrieve text of a Python Enhancement Proposal'
          url = 'https://peps.python.org/pep-%04d/' % num
          with urllib.request.urlopen(url) as s:
              return s.read()

      # remove (pop) an individual cached PEP from the cache
      key = get_pep.cache_key(42)
      with get_pep.cache_lock:
          get_pep.cache.pop(key, None)

   For the common use case of clearing or invalidating the cache, the
   decorator also provides a :meth:`cache_clear()` function which
   takes care of locking automatically, if needed:

   .. testcode::

      # no need for get_pep.cache_lock here
      get_pep.cache_clear()

   If `info` is set to :const:`True`, the wrapped function is
   instrumented with a :meth:`cache_info()` function that returns a
   :class:`CacheInfo` instance, a named tuple with fields `hits`,
   `misses`, `maxsize` and `currsize`, to help measure the
   effectiveness of the cache.

   .. note::

      This will incur a small performance penalty, so it has to be
      enabled explicitly.

   .. doctest::

      >>> @cached(cache=LRUCache(maxsize=32), info=True)
      ... def get_pep(num):
      ...     url = 'https://peps.python.org/pep-%04d/' % num
      ...     with urllib.request.urlopen(url) as s:
      ...         return s.read()

      >>> for n in 8, 290, 308, 320, 8, 218, 320, 279, 289, 320, 9991:
      ...     pep = get_pep(n)

      >>> get_pep.cache_info()
      CacheInfo(hits=3, misses=8, maxsize=32, currsize=8)

   The original underlying function is accessible through the
   :attr:`__wrapped__` attribute.  This can be used for introspection
   or for bypassing the cache.

   Decorating instance methods with :func:`cached` is not
   recommended, since the cache is then shared by all instances of
   the class.  Use :func:`cachedmethod` for instance methods instead.

   It is also possible to use a single shared cache object with
   multiple functions.  However, care must be taken that different
   cache keys are generated for each function, even for identical
   function arguments:

   .. doctest::
      :options: +ELLIPSIS

      >>> from cachetools.keys import hashkey
      >>> from functools import partial

      >>> # shared cache for integer sequences
      >>> numcache = {}

      >>> # compute Fibonacci numbers
      >>> @cached(numcache, key=partial(hashkey, 'fib'))
      ... def fib(n):
      ...     return n if n < 2 else fib(n - 1) + fib(n - 2)

      >>> # compute Lucas numbers
      >>> @cached(numcache, key=partial(hashkey, 'luc'))
      ... def luc(n):
      ...     return 2 - n if n < 2 else luc(n - 1) + luc(n - 2)

      >>> fib(42)
      267914296
      >>> luc(42)
      599074578
      >>> sorted(numcache.items())
      [..., (('fib', 42), 267914296), ..., (('luc', 42), 599074578)]


   Function invocations are *not* cached if any exceptions are raised.
   To cache some (or all) calls raising exceptions, additional
   function wrappers may be introduced which wrap exceptions as
   regular function results for caching purposes:

   .. testcode::

      @cached(cache=LRUCache(maxsize=10), info=True)
      def _get_pep_wrapped(num):
          url = "https://peps.python.org/pep-%04d/" % num
          try:
              with urllib.request.urlopen(url) as s:
                  return s.read()
          except urllib.error.HTTPError as e:
              # note that only HTTPError instances are cached
              return e

      def get_pep(num):
          "Retrieve text of a Python Enhancement Proposal"

          res = _get_pep_wrapped(num)
          if isinstance(res, Exception):
              raise res
          else:
              return res

      try:
          get_pep(100_000_000)
      except Exception as e:
          print(e, "-", _get_pep_wrapped.cache_info())

      try:
          get_pep(100_000_000)
      except Exception as e:
          print(e, "-", _get_pep_wrapped.cache_info())


   Curiously, default function arguments are not quite handled as one
   might expect, and also the use of positional vs. keyword arguments
   may lead to surprising results.  In the example below, `foo()`,
   `foo(1)` and `foo(a=1)` are treated as different function
   invocations, with separately cached results:

   .. doctest::

      >>> @cached(LRUCache(maxsize=100))
      ... def foo(a=1):
      ...     print(f"foo({a}) called")
      ...
      >>> foo()
      foo(1) called
      >>> foo()
      >>> foo(1)
      foo(1) called
      >>> foo(1)
      >>> foo(a=1)
      foo(1) called
      >>> foo(a=1)

   If consistent behavior is required, a private helper function may
   be introduced to avoid ambiguities, e.g.:

   .. doctest::

      >>> def foo(a=1):
      ...     return _foo(a)
      ...
      >>> @cached(LRUCache(maxsize=100))
      ... def _foo(a):
      ...     print(f"_foo({a}) called")
      ...
      >>> foo()
      _foo(1) called
      >>> foo()
      >>> foo(1)
      >>> foo(a=1)

   .. versionchanged:: 8.0

      Passing :const:`None` as the `cache` parameter is no longer
      supported, and now raises a :exc:`TypeError`.


.. decorator:: cachedmethod(cache, key=cachetools.keys.methodkey, lock=None, condition=None, info=False)

   Decorator to wrap an instance method with a memoizing callable that
   saves results in a cache.

   The main difference between this and the :func:`cached` function
   decorator is that `cache`, `lock` and `condition` are not objects
   but functions.  These will be called with `self` as their sole
   argument to retrieve the cache, lock and condition objects for the
   respective instance.

   .. note::

      As with :func:`cached`, the context manager obtained by calling
      `lock(self)` will only guard access to the cache itself.  It is
      the user's responsibility to handle concurrent calls to the
      underlying wrapped method in a multithreaded environment.
      Likewise, a condition variable returned by `condition(self)`
      must be associated with a lock returned by `lock(self)`.

   Similarly to the :func:`cached` function decorator, the `cache`,
   `key`, `lock` and `condition` parameters are also available as
   :attr:`cache`, :attr:`cache_key`, :attr:`cache_lock` and
   :attr:`cache_condition` attributes of the wrapped instance method.
   A :meth:`cache_clear()` function will also be provided, as well as
   an optional :meth:`cache_info()` function reporting per-instance
   cache statistics.

   Also, mostly for efficiency, this decorator requires that the
   :attr:`__dict__` attribute on each instance be a mutable mapping.
   This means it will not work with some types, such as those that
   specify :attr:`__slots__` without including :attr:`__dict__` as one
   of the defined slots.

   When combining :func:`cachedmethod` with other decorators that
   wrap the method, place :func:`cachedmethod` on top.  Decorating
   class methods or properties is not supported.

   One advantage of :func:`cachedmethod` over the :func:`cached`
   function decorator is that cache properties such as `maxsize` can
   be set at runtime:

   .. doctest::

      >>> class CachedPEPs:
      ...     def __init__(self, cachesize):
      ...         self.cache = LRUCache(maxsize=cachesize)
      ...         self.lock = threading.Lock()
      ...
      ...     @cachedmethod(lambda self: self.cache, lock=lambda self: self.lock, info=True)
      ...     def get(self, num):
      ...         """Retrieve text of a Python Enhancement Proposal"""
      ...         url = 'https://peps.python.org/pep-%04d/' % num
      ...         with urllib.request.urlopen(url) as s:
      ...             return s.read()

      >>> peps = CachedPEPs(cachesize=32)
      >>> for n in 8, 290, 308, 320, 8, 218, 320, 279, 289, 320, 9991:
      ...     pep = peps.get(n)

      >>> peps.get.cache_info()
      CacheInfo(hits=3, misses=8, maxsize=32, currsize=8)

      >>> # remove an individual cached PEP from the cache
      >>> key = peps.get.cache_key(320)
      >>> with peps.get.cache_lock:
      ...     del peps.get.cache[key]

      >>> peps.get.cache_info()
      CacheInfo(hits=3, misses=8, maxsize=32, currsize=7)

      >>> # remove all cached PEPs and clear cache info
      >>> peps.get.cache_clear()

      >>> peps.get.cache_info()
      CacheInfo(hits=0, misses=0, maxsize=32, currsize=0)

   The `key` function will be called as `key(self, *args, **kwargs)`
   to retrieve a suitable cache key.  Note that the default `key`
   function, :func:`cachetools.keys.methodkey`, ignores its first
   implicit argument, i.e. `self`.  This is mostly for historical
   reasons, but also ensures that `self` does not have to be hashable.

   You may provide a different `key` function,
   e.g. :func:`cachetools.keys.hashkey`, if you need `self` to be part
   of the cache key.

   Accessing a decorated method through its class, e.g.
   ``Cls.method``, yields a callable that takes the instance as its
   first positional argument, or as a keyword argument named after the
   wrapped method's first parameter.  Unlike the method of an
   instance, this callable does not provide the :attr:`cache`,
   :attr:`cache_lock`, etc. attributes or the :meth:`cache_clear()`
   and :meth:`cache_info()` functions, so this usage pattern is not
   encouraged.  Note also that pickling or deep-copying an instance
   restores its methods with fresh :meth:`cache_info()` statistics,
   i.e. with the hit and miss counts reset to zero.

   .. note::

      Once a decorated method has been accessed on an instance, a
      *shallow* copy of that instance, e.g. one made with
      :func:`copy.copy`, shares the method with the original, and it
      stays bound to the instance that accessed it first.  To avoid
      this, make shallow copies before any decorated method is
      accessed, use :func:`copy.deepcopy`, or define a
      :meth:`__copy__` method that creates the copy from scratch.

   When using a shared cache for multiple methods, be aware that
   different cache keys must be created for each method even when
   function arguments are the same, just as with the :func:`cached`
   decorator:

   .. testcode::

      from cachetools.keys import methodkey
      from functools import partial

      class CachedReferences:

          def __init__(self, cachesize):
              self.cache = LRUCache(maxsize=cachesize)

          @cachedmethod(lambda self: self.cache, key=partial(methodkey, method='pep'))
          def get_pep(self, num):
              """Retrieve text of a Python Enhancement Proposal"""
              url = 'https://peps.python.org/pep-%04d/' % num
              with urllib.request.urlopen(url) as s:
                  return s.read()

          @cachedmethod(lambda self: self.cache, key=partial(methodkey, method='rfc'))
          def get_rfc(self, num):
              """Retrieve text of an IETF Request for Comments"""
              url = 'https://www.rfc-editor.org/rfc/rfc%d.txt' % num
              with urllib.request.urlopen(url) as s:
                  return s.read()

      docs = CachedReferences(cachesize=100)
      print("PEP #20: %s" % docs.get_pep(20))
      print("RFC #20: %s" % docs.get_rfc(20))
      assert len(docs.cache) == 2

   .. testoutput::
      :hide:
      :options: +ELLIPSIS

      PEP #20: ...
      RFC #20: ...

   Note how keyword arguments are used with :func:`functools.partial`
   to create distinct cache keys, to avoid issues with
   :func:`~cachetools.keys.methodkey` skipping its initial `self`
   argument.

   .. versionchanged:: 7.0

      Added the `info` option for reporting per-instance cache
      statistics.

      :func:`cachedmethod` attributes (:attr:`cache`,
      :attr:`cache_lock`, etc.) are now implemented as properties for
      instance methods, and are finally officially supported.

      Require :attr:`__dict__` to be a mutable mapping to support
      per-instance :meth:`cache_info()`.

      Returning :const:`None` from `cache(self)` is no longer
      supported.

   .. versionchanged:: 8.0

      Using :func:`cachedmethod` with :func:`classmethod` is no longer
      supported, and now raises a :exc:`TypeError`.  This is mostly
      due to the fact that chaining descriptors, i.e. using
      descriptors with :func:`classmethod`, was deprecated in Python
      3.11 and removed in Python 3.13.

      Applying another decorator that wraps the method on top of
      :func:`cachedmethod` is no longer supported, and now raises a
      :exc:`TypeError` when the method is called.

      Using :func:`cachedmethod` with an instance that does not
      provide a mutable :attr:`__dict__` attribute is no longer
      supported, and now raises a :exc:`TypeError`.

.. autoclass:: CacheInfo

   A named tuple with the fields `hits`, `misses`, `maxsize` and
   `currsize`, as returned by the :meth:`cache_info()` function of the
   :func:`cached` and :func:`cachedmethod` decorators.  If the
   decorator's `cache` is a :class:`Cache` instance, `maxsize` and
   `currsize` report its :attr:`~Cache.maxsize` and
   :attr:`~Cache.currsize` properties.  For any other mutable mapping,
   `maxsize` is :const:`None` and `currsize` is `len(cache)`, so
   custom cache classes used with `info=True` must support
   :func:`len`.

   .. versionchanged:: 8.0

      :class:`CacheInfo` is now part of the public API.  Cache objects
      that are not :class:`Cache` instances must support :func:`len`
      when used with `info=True`.


*****************************************************************
:mod:`cachetools.keys` --- Key functions for memoizing decorators
*****************************************************************

.. module:: cachetools.keys

This module provides several functions that can be used as key
functions with the :func:`~cachetools.cached` and
:func:`~cachetools.cachedmethod` decorators:

.. autofunction:: hashkey

   This function returns a :class:`tuple` instance suitable as a cache
   key, provided the positional and keyword arguments are hashable.

.. autofunction:: methodkey

   This function is similar to :func:`hashkey`, but ignores its
   first positional argument, i.e. `self` when used with the
   :func:`~cachetools.cachedmethod` decorator.

.. autofunction:: typedkey

   This function is similar to :func:`hashkey`, but arguments of
   different types will yield distinct cache keys.  For example,
   `typedkey(3)` and `typedkey(3.0)` will return different results.

.. autofunction:: typedmethodkey

   This function is similar to :func:`typedkey`, but ignores its
   first positional argument, i.e. `self` when used with the
   :func:`~cachetools.cachedmethod` decorator.

These functions can also be helpful when implementing custom key
functions for handling some non-hashable arguments.  For example,
calling the following function with a dictionary as its `env` argument
will raise a :exc:`TypeError`, since :class:`dict` is not hashable::

  @cached(LRUCache(maxsize=128))
  def foo(x, y, z, env={}):
      pass

However, if `env` always holds only hashable values itself, a custom
key function can be written that handles the `env` keyword argument
specially::

  def envkey(*args, env={}, **kwargs):
      key = hashkey(*args, **kwargs)
      key += tuple(sorted(env.items()))
      return key

The ``envkey`` function can then be used in decorator declarations
like this::

  @cached(LRUCache(maxsize=128), key=envkey)
  def foo(x, y, z, env={}):
      pass

  foo(1, 2, 3, env=dict(a='a', b='b'))


****************************************************************************
:mod:`cachetools.func` --- :func:`functools.lru_cache`-compatible decorators
****************************************************************************

.. module:: cachetools.func

To ease migration from (or to) :func:`functools.lru_cache`, this
module provides several memoizing function decorators with a similar
API.  All these decorators wrap a function with a memoizing callable
that saves up to `maxsize` results, using different caching
strategies.  If `maxsize` is set to :const:`None`, the size limit is
disabled and the cache can grow without bound.  For :func:`ttl_cache`,
the time-to-live still applies, so cached results expire after `ttl`
even without a size limit.

If the optional argument `typed` is set to :const:`True`, function
arguments of different types will be cached separately.  For example,
`f(3)` and `f(3.0)` will be treated as distinct calls with distinct
results.

If a `user_function` is specified instead, it must be a callable.
This allows the decorator to be applied directly to a user function,
leaving the `maxsize` at its default value of 128::

  @cachetools.func.lru_cache
  def count_vowels(sentence):
      sentence = sentence.casefold()
      return sum(sentence.count(vowel) for vowel in 'aeiou')

The wrapped function is instrumented with a :meth:`cache_parameters`
function that returns a new :class:`dict` showing the values for
`maxsize` and `typed`.  This is for information purposes only.
Mutating the values has no effect.

The wrapped function is also instrumented with :meth:`cache_info` and
:meth:`cache_clear` functions to provide information about cache
performance and clear the cache.  Please see the
:func:`functools.lru_cache` documentation for details.  Also note that
all the decorators in this module are thread-safe.

As with :func:`functools.lru_cache`, decorating a method shares the
cache among all instances of its class.


.. decorator:: fifo_cache(user_function)
               fifo_cache(maxsize=128, typed=False)

   Decorator that wraps a function with a memoizing callable that
   saves up to `maxsize` results based on a First In First Out
   (FIFO) algorithm.

.. decorator:: lfu_cache(user_function)
               lfu_cache(maxsize=128, typed=False)

   Decorator that wraps a function with a memoizing callable that
   saves up to `maxsize` results based on a Least Frequently Used
   (LFU) algorithm.

.. decorator:: lru_cache(user_function)
               lru_cache(maxsize=128, typed=False)

   Decorator that wraps a function with a memoizing callable that
   saves up to `maxsize` results based on a Least Recently Used (LRU)
   algorithm.

.. decorator:: rr_cache(user_function)
               rr_cache(maxsize=128, choice=random.choice, typed=False)

   Decorator that wraps a function with a memoizing callable that
   saves up to `maxsize` results based on a Random Replacement (RR)
   algorithm.

.. decorator:: ttl_cache(user_function)
               ttl_cache(maxsize=128, ttl=600, timer=time.monotonic, typed=False)

   Decorator that wraps a function with a memoizing callable that
   saves up to `maxsize` results based on a Least Recently Used (LRU)
   algorithm with a per-item time-to-live (TTL) value.  By default,
   the time-to-live is set to 600 seconds and :func:`time.monotonic`
   is used to retrieve the current time.

.. _@lru_cache: https://docs.python.org/3/library/functools.html#functools.lru_cache
.. _cache algorithm: https://en.wikipedia.org/wiki/Cache_algorithms
.. _cache stampede: https://en.wikipedia.org/wiki/Cache_stampede
.. _condition variable: https://docs.python.org/3/library/threading.html#condition-objects
.. _context manager: https://docs.python.org/3/glossary.html#term-context-manager
.. _mapping: https://docs.python.org/3/glossary.html#term-mapping
.. _mutable: https://docs.python.org/3/glossary.html#term-mutable
.. _pickled: https://docs.python.org/3/library/pickle.html
.. _thread-safe: https://en.wikipedia.org/wiki/Thread_safety
