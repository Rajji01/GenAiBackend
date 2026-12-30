"""Per-key token bucket (walk-8's narration pattern, lifted as the hub spine).

Lazy refill (`tokens += elapsed * rate`), monotonic injectable clock, a Lock
for concurrent transports, per-key isolation — a greedy agent starves only
itself. Refusal carries EXACT arithmetic retry-after seconds."""

from __future__ import annotations

import threading
import time


class TokenBuckets:
    def __init__(self, capacity: float = 20.0, rate: float = 1.0, clock=time.monotonic) -> None:
        self.capacity = capacity
        self.rate = rate
        self._clock = clock
        self._lock = threading.Lock()
        self._state: dict[int, tuple[float, float]] = {}  # key_id -> (tokens, last_ts)

    def try_take(self, key_id: int) -> tuple[bool, float]:
        """(allowed, retry_after_seconds). retry_after is 0.0 when allowed."""
        now = self._clock()
        with self._lock:
            tokens, last = self._state.get(key_id, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.rate)
            if tokens >= 1.0:
                self._state[key_id] = (tokens - 1.0, now)
                return True, 0.0
            self._state[key_id] = (tokens, now)
            return False, (1.0 - tokens) / self.rate
