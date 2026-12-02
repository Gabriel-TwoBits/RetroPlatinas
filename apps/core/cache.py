"""Counters kept in the cache, shared by the checks that rate-limit or flag repeated events."""

from django.core.cache import cache


def count_in_window(key, window):
    """Counts one event under `key`: the events since the window opened, on the first of them."""
    timeout = int(window.total_seconds())
    if cache.add(key, 1, timeout=timeout):
        return 1
    try:
        count = cache.incr(key)
    except ValueError:
        # The window expired between `add` and `incr`.
        cache.set(key, 1, timeout=timeout)
        return 1
    if count == 1:
        # The key expired between `incr`'s existence check and Redis INCR, which recreated it
        # without an expiry; left so, the window would never close.
        cache.touch(key, timeout)
    return count
