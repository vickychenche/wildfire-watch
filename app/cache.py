"""
Day-level in-memory cache.

Wildfire Parquet only updates about once a day, so we cache API query
results until the UTC calendar day changes instead of re-running DuckDB
on every page refresh.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Callable


class DayCache:
    def __init__(self) -> None:
        self._day: date | None = None
        self._store: dict[str, Any] = {}

    def _today(self) -> date:
        return datetime.now(timezone.utc).date()

    def get_or_set(self, key: str, builder: Callable[[], Any]) -> Any:
        today = self._today()
        if self._day != today:
            self._day = today
            self._store.clear()
        if key not in self._store:
            self._store[key] = builder()
        return self._store[key]

    def clear(self) -> None:
        self._day = None
        self._store.clear()


cache = DayCache()


class TtlCache:
    """Short TTL cache for live BC API responses (default 15 minutes)."""

    def __init__(self, ttl_seconds: int = 900) -> None:
        self.ttl_seconds = ttl_seconds
        self._store: dict[str, tuple[float, Any]] = {}

    def get_or_set(self, key: str, builder: Callable[[], Any]) -> Any:
        now = datetime.now(timezone.utc).timestamp()
        hit = self._store.get(key)
        if hit and (now - hit[0]) < self.ttl_seconds:
            return hit[1]
        value = builder()
        self._store[key] = (now, value)
        return value

    def clear(self) -> None:
        self._store.clear()


live_cache = TtlCache(ttl_seconds=900)
