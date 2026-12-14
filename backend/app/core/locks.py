"""Async mutex lock manager for accounts, Android devices, and Chrome profiles."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class LockState:
    key: str
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    holder: str = ""
    acquired_at: datetime | None = None


class ResourceLockManager:
    """Prevents concurrent publish/automation collisions on the same account/device/profile."""

    def __init__(self) -> None:
        self._locks: dict[str, LockState] = {}
        self._guard = asyncio.Lock()

    async def _get_state(self, key: str) -> LockState:
        async with self._guard:
            if key not in self._locks:
                self._locks[key] = LockState(key=key)
            return self._locks[key]

    @asynccontextmanager
    async def acquire(self, *resource_keys: str, holder: str = "task"):
        """Acquire one or more resource locks in deterministic sorted order to prevent deadlocks."""
        unique_sorted = sorted({k for k in resource_keys if k})
        states = [await self._get_state(k) for k in unique_sorted]
        acquired: list[LockState] = []
        try:
            for st in states:
                await st.lock.acquire()
                st.holder = holder
                st.acquired_at = datetime.now(timezone.utc)
                acquired.append(st)
            yield unique_sorted
        finally:
            for st in reversed(acquired):
                st.holder = ""
                st.acquired_at = None
                st.lock.release()

    def snapshot(self) -> list[dict]:
        return [
            {
                "key": st.key,
                "locked": st.lock.locked(),
                "holder": st.holder,
                "acquired_at": st.acquired_at.isoformat() if st.acquired_at else None,
            }
            for st in self._locks.values()
        ]


resource_locks = ResourceLockManager()
