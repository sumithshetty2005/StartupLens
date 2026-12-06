"""Async Redis cache with an in-memory-compatible FakeRedis fallback."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

from redis.asyncio import Redis

from src.rag.config import settings

logger = logging.getLogger(__name__)


class AsyncCacheManager:
    TTL_SECONDS = 86_400

    def __init__(self, redis_url: str | None = None) -> None:
        self.redis_url = redis_url or settings.REDIS_URL
        self.client: Any = None
        self.is_fallback = False
        self._fallback_reason: str | None = None

    async def connect(self) -> None:
        if self.client is not None:
            return
        client = Redis.from_url(self.redis_url, socket_connect_timeout=1.0, decode_responses=True)
        try:
            await client.ping()
            self.client = client
            self.is_fallback = False
            logger.info("Redis cache connected", extra={"cache_backend": "redis"})
        except Exception as error:
            await client.aclose()
            from fakeredis.aioredis import FakeRedis

            self.client = FakeRedis(decode_responses=True)
            self.is_fallback = True
            self._fallback_reason = str(error)
            logger.warning(
                "Redis unavailable; using in-memory FakeRedis fallback",
                extra={"cache_backend": "fakeredis_fallback", "error": str(error)},
            )

    @staticmethod
    def cache_key(query: str, namespace: str = "rag") -> str:
        normalized = re.sub(r"\s+", " ", query).strip().casefold()
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        return f"startuplens:v2:{namespace}:{digest}"

    async def get_json(self, query: str, namespace: str = "rag") -> dict | None:
        await self.connect()
        try:
            payload = await self.client.get(self.cache_key(query, namespace))
            return json.loads(payload) if payload else None
        except Exception:
            logger.exception("Cache read failed", extra={"cache_backend": self.backend_name})
            return None

    async def set_json(
        self,
        query: str,
        value: dict,
        ttl: int = TTL_SECONDS,
        namespace: str = "rag",
    ) -> None:
        await self.connect()
        try:
            await self.client.set(
                self.cache_key(query, namespace),
                json.dumps(value, ensure_ascii=False),
                ex=ttl,
            )
        except Exception:
            logger.exception("Cache write failed", extra={"cache_backend": self.backend_name})

    async def ping(self) -> bool:
        await self.connect()
        try:
            return bool(await self.client.ping())
        except Exception:
            logger.exception("Cache health check failed")
            return False

    @property
    def backend_name(self) -> str:
        return "fakeredis_fallback" if self.is_fallback else "redis"

    async def close(self) -> None:
        if self.client is not None:
            close = getattr(self.client, "aclose", None) or getattr(self.client, "close", None)
            if close:
                result = close()
                if hasattr(result, "__await__"):
                    await result
            self.client = None
