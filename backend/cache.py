"""Tiny thread-safe TTL cache + JSON disk cache for slow GEE computations."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

_lock = threading.Lock()
_store: dict[str, tuple[float, object]] = {}


def get(key: str):
    with _lock:
        entry = _store.get(key)
        if entry is None:
            return None
        expires, value = entry
        if time.time() > expires:
            del _store[key]
            return None
        return value


def put(key: str, value, ttl_seconds: float):
    with _lock:
        _store[key] = (time.time() + ttl_seconds, value)


def cached(key: str, ttl_seconds: float, producer, force: bool = False):
    """Return cached value or compute via producer() and cache it.

    force=True recomputes and replaces the entry (used by the cache warmer,
    which refreshes shortly BEFORE expiry so users never pay the compute cost).
    """
    if not force:
        value = get(key)
        if value is not None:
            return value
    value = producer()
    put(key, value, ttl_seconds)
    return value


def disk_get(path: Path):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
    return None


def disk_put(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
