"""Simple TTL cache for recommendation results."""
import time

_cache: dict[str, dict] = {}
CACHE_TTL = 3600  # 1 hour


def cache_get(key: str) -> dict | None:
    entry = _cache.get(key)
    if entry and time.time() - entry["ts"] < CACHE_TTL:
        return entry["result"]
    if entry:
        del _cache[key]
    return None


def cache_set(key: str, result: dict):
    _cache[key] = {"result": result, "ts": time.time()}
    # Evict old entries if cache grows too large
    if len(_cache) > 500:
        cutoff = time.time() - CACHE_TTL
        stale = [k for k, v in _cache.items() if v["ts"] < cutoff]
        for k in stale:
            del _cache[k]
