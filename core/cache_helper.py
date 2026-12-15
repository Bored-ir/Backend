"""Small JSON cache helper with scoped invalidation and failure fallback."""

import hashlib
import json
import logging
import secrets
import time

from django.conf import settings
from django.core.cache import caches
from django.core.serializers.json import DjangoJSONEncoder
from redis.exceptions import RedisError


logger = logging.getLogger(__name__)
_MISSING = object()


class JSONSerializer:
    """Use JSON for cache values instead of pickle-based deserialization."""

    def dumps(self, value):
        return json.dumps(value, cls=DjangoJSONEncoder, separators=(",", ":")).encode()

    def loads(self, value):
        try:
            return json.loads(value)
        except (TypeError, ValueError, UnicodeDecodeError) as exc:
            raise RedisError("Invalid JSON cache value.") from exc


class CacheHelper:
    """Cache JSON-compatible data without making Redis a source of truth.

    Callers provide a domain namespace, an invalidation group, and all
    parameters that affect the result. Cache failures always fall back to the
    supplied loader. Group generations avoid scanning or clearing Redis keys.
    """

    CACHE_ALIAS = "burndown"
    LOCK_TTL_SECONDS = 3
    STAMPEDE_WAIT_ATTEMPTS = 10
    STAMPEDE_WAIT_SECONDS = 0.01

    @classmethod
    def _cache(cls):
        return caches[cls.CACHE_ALIAS]

    @classmethod
    def delete_key(cls, key):
        """Delete one application cache key, tolerating Redis outages."""
        try:
            return cls._cache().delete(key)
        except RedisError:
            logger.error("Application cache key deletion failed.")
            return False

    @staticmethod
    def _digest(value):
        canonical = json.dumps(
            value,
            cls=DjangoJSONEncoder,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def _group_key(cls, namespace, group):
        return f"cache:v1:{namespace}:group:{cls._digest(group)}"

    @classmethod
    def _entry_key(cls, namespace, group, generation, parameters):
        return f"cache:v1:{namespace}:entry:{cls._digest([group, generation, parameters])}"

    @classmethod
    def _get_group_generation(cls, cache, namespace, group, timeout):
        key = cls._group_key(namespace, group)
        generation_ttl = max(timeout * 3, 60)
        generation = cache.get(key)
        if generation is not None:
            return generation

        candidate = secrets.token_hex(16)
        if cache.add(key, candidate, timeout=generation_ttl):
            return candidate
        return cache.get(key) or candidate

    @staticmethod
    def _decode(payload):
        if not isinstance(payload, str):
            raise ValueError("Cached JSON payload has an unexpected type.")
        return json.loads(payload)

    @classmethod
    def _read(cls, cache, key):
        payload = cache.get(key, _MISSING)
        if payload is _MISSING:
            return _MISSING
        try:
            return cls._decode(payload)
        except (TypeError, ValueError, json.JSONDecodeError):
            cache.delete(key)
            logger.warning("Discarded malformed application cache entry.")
            return _MISSING

    @classmethod
    def remember_json(
        cls,
        *,
        namespace,
        group,
        parameters,
        loader,
        timeout=None,
    ):
        """Return cached JSON data, loading and caching it on a miss."""
        if not getattr(settings, "BURNDOWN_CACHE_ENABLED", True):
            return loader()

        timeout = timeout or settings.BURNDOWN_CACHE_TTL_SECONDS
        max_bytes = settings.BURNDOWN_CACHE_MAX_ENTRY_BYTES
        cache = cls._cache()
        try:
            generation = cls._get_group_generation(
                cache, namespace, group, timeout
            )
        except RedisError:
            logger.warning("Application cache read failed; bypassing cache.")
            return loader()

        key = cls._entry_key(namespace, group, generation, parameters)
        try:
            cached = cls._read(cache, key)
        except RedisError:
            logger.warning("Application cache read failed; bypassing cache.")
            return loader()
        if cached is not _MISSING:
            return cached

        lock_key = f"{key}:lock"
        try:
            acquired = cache.add(lock_key, 1, timeout=cls.LOCK_TTL_SECONDS)
        except RedisError:
            logger.warning("Application cache lock failed; bypassing cache.")
            return loader()

        if not acquired:
            for _ in range(cls.STAMPEDE_WAIT_ATTEMPTS):
                time.sleep(cls.STAMPEDE_WAIT_SECONDS)
                try:
                    cached = cls._read(cache, key)
                except RedisError:
                    logger.warning("Application cache read failed; bypassing cache.")
                    return loader()
                if cached is not _MISSING:
                    return cached

        try:
            result = loader()
            try:
                payload = json.dumps(
                    result,
                    cls=DjangoJSONEncoder,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            except (TypeError, ValueError):
                logger.warning("Skipped non-JSON application cache value.")
                return result
            if len(payload.encode("utf-8")) <= max_bytes:
                try:
                    cache.set(key, payload, timeout=timeout)
                except RedisError:
                    logger.warning(
                        "Application cache write failed; returning database result."
                    )
                    return result
            return cls._decode(payload)
        finally:
            if acquired:
                try:
                    cache.delete(lock_key)
                except RedisError:
                    logger.debug("Application cache lock cleanup failed.")

    @classmethod
    def invalidate_group(cls, *, namespace, group, timeout=None):
        """Advance a scoped generation so old entries become unreachable.

        Invalidation still runs while reads are disabled so re-enabling the
        cache cannot revive entries left over from before a write.
        """
        timeout = timeout or settings.BURNDOWN_CACHE_TTL_SECONDS
        generation_ttl = max(timeout * 3, 60)
        cache = cls._cache()
        key = cls._group_key(namespace, group)
        try:
            cache.set(key, secrets.token_hex(16), timeout=generation_ttl)
        except RedisError:
            logger.error("Application cache invalidation failed.")
