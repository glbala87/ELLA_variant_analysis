import threading
import time
import hashlib
import json
import functools
import logging

log = logging.getLogger(__name__)

_CLEANUP_INTERVAL = 60  # seconds


class TTLCache:
    """Thread-safe in-memory cache with TTL and max size."""

    def __init__(self, max_size=1024, default_ttl=60):
        self._cache = {}  # key -> (value, expire_time)
        self._lock = threading.RLock()
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._hits = 0
        self._misses = 0

        # Start periodic cleanup thread
        self._cleanup_stop = threading.Event()
        self._cleanup_thread = threading.Thread(
            target=self._periodic_cleanup,
            name="cache-cleanup",
            daemon=True,
        )
        self._cleanup_thread.start()

    def _periodic_cleanup(self):
        """Remove expired entries every _CLEANUP_INTERVAL seconds."""
        while not self._cleanup_stop.wait(timeout=_CLEANUP_INTERVAL):
            self._remove_expired()

    def _remove_expired(self):
        """Remove all expired entries from the cache."""
        now = time.monotonic()
        with self._lock:
            expired_keys = [
                k for k, (_, expire_time) in self._cache.items()
                if now >= expire_time
            ]
            for key in expired_keys:
                del self._cache[key]
            if expired_keys:
                log.debug("Cleaned up %d expired cache entries", len(expired_keys))

    def get(self, key):
        """Return value if exists and not expired, else None."""
        with self._lock:
            if key in self._cache:
                value, expire_time = self._cache[key]
                if time.monotonic() < expire_time:
                    self._hits += 1
                    return value
                else:
                    # Expired, remove it
                    del self._cache[key]
            self._misses += 1
            return None

    def set(self, key, value, ttl=None):
        """Set with TTL, evict oldest if over max_size."""
        if ttl is None:
            ttl = self._default_ttl
        with self._lock:
            # Evict oldest entries if at capacity (and key is new)
            if key not in self._cache and len(self._cache) >= self._max_size:
                # Remove the entry with the earliest expire_time
                oldest_key = min(self._cache, key=lambda k: self._cache[k][1])
                del self._cache[oldest_key]
            self._cache[key] = (value, time.monotonic() + ttl)

    def delete(self, key):
        """Delete a single key from the cache."""
        with self._lock:
            self._cache.pop(key, None)

    def invalidate_pattern(self, pattern):
        """Delete all keys matching pattern (simple string prefix match)."""
        with self._lock:
            keys_to_delete = [k for k in self._cache if k.startswith(pattern)]
            for key in keys_to_delete:
                del self._cache[key]
            if keys_to_delete:
                log.debug("Invalidated %d cache keys matching '%s'", len(keys_to_delete), pattern)

    def clear(self):
        """Clear all entries and reset stats."""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def stats(self):
        """Return dict with hits, misses, size, hit_rate."""
        with self._lock:
            total = self._hits + self._misses
            return {
                "hits": self._hits,
                "misses": self._misses,
                "size": len(self._cache),
                "max_size": self._max_size,
                "hit_rate": round(self._hits / total, 4) if total > 0 else 0.0,
            }

    def cache_stats_json(self):
        """Return cache stats as a JSON-serializable dict for the metrics endpoint."""
        with self._lock:
            total = self._hits + self._misses
            return {
                "hits": self._hits,
                "misses": self._misses,
                "size": len(self._cache),
                "max_size": self._max_size,
                "hit_rate": round(self._hits / total, 4) if total > 0 else 0.0,
                "default_ttl": self._default_ttl,
                "cleanup_interval": _CLEANUP_INTERVAL,
            }


# Global cache instance
cache = TTLCache()


def _make_key(prefix, args, kwargs):
    """Hash the args to produce a cache key. Skip 'self' if present."""
    # Convert args to something hashable; skip first arg if it looks like self
    key_args = args
    if key_args and hasattr(key_args[0], "__dict__") and not isinstance(key_args[0], (str, int, float, list, dict, tuple)):
        key_args = key_args[1:]
    try:
        raw = json.dumps({"a": key_args, "k": kwargs}, sort_keys=True, default=str)
    except (TypeError, ValueError):
        raw = str(key_args) + str(kwargs)
    args_hash = hashlib.md5(raw.encode("utf-8")).hexdigest()
    return "{}:{}".format(prefix, args_hash)


def cached(ttl=60, key_prefix=None):
    """Decorator for caching function results."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            prefix = key_prefix or func.__qualname__
            cache_key = _make_key(prefix, args, kwargs)
            result = cache.get(cache_key)
            if result is not None:
                return result
            result = func(*args, **kwargs)
            cache.set(cache_key, result, ttl=ttl)
            return result
        wrapper.cache_clear = lambda: cache.invalidate_pattern(key_prefix or func.__qualname__)
        return wrapper
    return decorator
