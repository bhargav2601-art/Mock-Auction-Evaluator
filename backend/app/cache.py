import json
import logging
import threading
import time
from collections import OrderedDict
from typing import Any, Optional

from app.config import get_settings

logger = logging.getLogger(__name__)


class CacheService:
    """Redis-backed cache with automatic, thread-safe in-memory TTL fallback."""

    def __init__(self, max_items: int = 1024):
        self.settings = get_settings()
        self.max_items = max_items
        self._mem: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._lock = threading.Lock()
        self._redis = None
        self.backend = "memory"

        if self.settings.cache_enabled and self.settings.redis_url:
            try:
                import redis  # type: ignore

                client = redis.Redis.from_url(
                    self.settings.redis_url,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                    decode_responses=True,
                )
                client.ping()
                self._redis = client
                self.backend = "redis"
                logger.info("Connected to Redis cache")
            except Exception:
                self._redis = None
                self.backend = "memory"

    def get(self, key: str) -> Optional[Any]:
        if not self.settings.cache_enabled:
            return None
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                return json.loads(raw) if raw is not None else None
            except Exception:
                pass
        with self._lock:
            entry = self._mem.get(key)
            if entry is None:
                return None
            exp, raw = entry
            if time.monotonic() > exp:
                del self._mem[key]
                return None
            self._mem.move_to_end(key)
            return json.loads(raw)

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        if not self.settings.cache_enabled:
            return
        ttl_s = ttl if ttl is not None else self.settings.cache_ttl_seconds
        raw = json.dumps(value, default=str)
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl_s, raw)
                return
            except Exception:
                pass
        with self._lock:
            self._mem[key] = (time.monotonic() + ttl_s, raw)
            self._mem.move_to_end(key)
            while len(self._mem) > self.max_items:
                self._mem.popitem(last=False)

    def invalidate_prefix(self, prefix: str) -> None:
        if self._redis is not None:
            try:
                for k in self._redis.scan_iter(f"{prefix}*"):
                    self._redis.delete(k)
            except Exception:
                pass
        with self._lock:
            keys = [k for k in self._mem if k.startswith(prefix)]
            for k in keys:
                del self._mem[k]


cache = CacheService()
