"""Per-tenant request rate limiting (denial-of-wallet control).

Fixed one-minute window in Redis (shared across API replicas). If Redis is unreachable the
limiter falls back to an in-process window and logs a warning; it never fails open silently.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict

import redis

from agentic.core.observability.logging import get_logger

log = get_logger(__name__)


class RateLimiter:
    def __init__(self, redis_url: str) -> None:
        self._redis: redis.Redis | None = None
        try:
            self._redis = redis.Redis.from_url(redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)
        except (ValueError, redis.RedisError):
            log.warning("redis URL invalid; using in-process rate limiting")
        self._local: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def ping(self) -> bool:
        try:
            return bool(self._redis and self._redis.ping())
        except redis.RedisError:
            return False

    def hit(self, key: str, limit: int) -> tuple[bool, int]:
        """Record one request for key. Returns (allowed, remaining) for the current minute."""
        window = int(time.time() // 60)
        if self._redis is not None:
            try:
                redis_key = f"rl:{key}:{window}"
                count = int(self._redis.incr(redis_key))
                if count == 1:
                    self._redis.expire(redis_key, 65)
                return count <= limit, max(0, limit - count)
            except redis.RedisError:
                log.warning("redis unavailable for rate limiting; falling back to in-process counter")
        with self._lock:
            now = time.time()
            bucket = [t for t in self._local[key] if now - t < 60]
            bucket.append(now)
            self._local[key] = bucket
            count = len(bucket)
        return count <= limit, max(0, limit - count)
