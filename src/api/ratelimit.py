import threading
import time
import logging

log = logging.getLogger(__name__)


class TokenBucket:
    """Per-identifier token bucket for rate limiting."""

    def __init__(self, rate, capacity):
        self.rate = rate  # tokens per second
        self.capacity = capacity
        self.tokens = capacity
        self.last_refill = time.monotonic()
        self.last_used = time.monotonic()

    def consume(self):
        """Try to consume a token. Returns (allowed, retry_after)."""
        now = time.monotonic()
        elapsed = now - self.last_refill
        self.last_refill = now
        self.last_used = now

        # Refill tokens based on elapsed time
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)

        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True, 0.0
        else:
            # Time until one token is available
            retry_after = (1.0 - self.tokens) / self.rate
            return False, retry_after


class RateLimiter:
    """Thread-safe rate limiter with per-identifier buckets."""

    def __init__(self, default_rate=100, default_capacity=100, cleanup_interval=300):
        self._buckets = {}  # identifier -> TokenBucket
        self._lock = threading.RLock()
        self.default_rate = default_rate  # requests per minute
        self.default_capacity = default_capacity
        self.cleanup_interval = cleanup_interval
        self._last_cleanup = time.monotonic()

    def check(self, identifier, rate_override=None):
        """Check if request is allowed. Returns (allowed, headers_dict)."""
        rate_per_minute = rate_override if rate_override is not None else self.default_rate
        rate_per_second = rate_per_minute / 60.0
        capacity = rate_per_minute  # burst capacity equals per-minute rate

        with self._lock:
            self._maybe_cleanup()

            if identifier not in self._buckets:
                self._buckets[identifier] = TokenBucket(rate_per_second, capacity)

            bucket = self._buckets[identifier]
            # Update rate if override changed
            bucket.rate = rate_per_second
            bucket.capacity = capacity

            allowed, retry_after = bucket.consume()

            headers = {
                "X-RateLimit-Limit": str(rate_per_minute),
                "X-RateLimit-Remaining": str(max(0, int(bucket.tokens))),
                "X-RateLimit-Reset": str(int(time.time() + (bucket.capacity - bucket.tokens) / bucket.rate)),
            }

            if not allowed:
                headers["Retry-After"] = str(int(retry_after) + 1)

            return allowed, headers

    def _maybe_cleanup(self):
        """Trigger cleanup if enough time has passed."""
        now = time.monotonic()
        if now - self._last_cleanup > self.cleanup_interval:
            self._cleanup_stale()
            self._last_cleanup = now

    def _cleanup_stale(self):
        """Remove buckets not used in cleanup_interval."""
        now = time.monotonic()
        stale_keys = [
            key for key, bucket in self._buckets.items()
            if now - bucket.last_used > self.cleanup_interval
        ]
        for key in stale_keys:
            del self._buckets[key]
        if stale_keys:
            log.debug("Cleaned up %d stale rate limit buckets", len(stale_keys))


rate_limiter = RateLimiter()
