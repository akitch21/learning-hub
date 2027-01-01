"""Single-process rate limiting for the one-replica deployment.

Global ceilings protect the server when clients rotate account names. Entries
expire after the sliding window and are bounded by the global ceiling.
"""
from collections import deque
from threading import Lock
from time import monotonic
from typing import Callable


class RateLimiter:
    def __init__(self, per_key: int, total: int, window: float, clock: Callable[[], float] = monotonic):
        self.per_key = per_key
        self.total = total
        self.window = window
        self.clock = clock
        self._lock = Lock()
        self._all: deque[float] = deque()
        self._keys: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        with self._lock:
            now = self.clock()
            cutoff = now - self.window
            while self._all and self._all[0] <= cutoff:
                self._all.popleft()
            for old_key, times in list(self._keys.items()):
                while times and times[0] <= cutoff:
                    times.popleft()
                if not times:
                    del self._keys[old_key]
            if len(self._all) >= self.total:
                return False
            times = self._keys.setdefault(key, deque())
            if len(times) >= self.per_key:
                return False
            times.append(now)
            self._all.append(now)
            return True

    def reset_key(self, key: str) -> None:
        with self._lock:
            self._keys.pop(key, None)


login_limits = RateLimiter(per_key=5, total=60, window=60)
registration_limits = RateLimiter(per_key=10, total=10, window=60)
