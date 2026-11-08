"""
Per-key token-bucket budget for the MCP transport (§3-14 Walk 8).

MCP Day 4 shipped POST /mcp with an honest flag: the LLM rate limiter was
deliberately NOT reused (an MCP tool call is a microsecond SELECT, not the
expensive generative path — guarding it with the generative quota would be
cargo-culting, §3-7), and "the honest next step for abuse is a per-key MCP
call budget (token bucket) — flagged, not faked." This module is that step.

Why a TOKEN BUCKET here, when /enrich already uses a SLIDING WINDOW
(rate_limiter.py)? Because the two paths abuse differently:
- /enrich protects a hard EXTERNAL quota (5/min on Gemini) — a sliding
  window mirrors the provider's own accounting, so "will the next call
  succeed upstream?" has an exact answer.
- /mcp protects OUR OWN cheap capacity from a greedy client (an agent
  looping a tool 10k times). The right shape there is "generous BURST,
  bounded SUSTAINED rate": a legitimate agent fires 5–10 calls in one
  reasoning step (the burst), but nothing legitimate calls 10k/minute
  (the sustained cap). A bucket encodes exactly that pair — capacity =
  burst, refill rate = sustained — where a window of the same average
  rate would punish the honest burst.

Mechanics: lazy refill (tokens += elapsed × rate, capped at capacity,
computed on access — no background thread), one bucket per api-key hash
(per-key isolation: one greedy client starves only itself), injectable
clock (the circuit_breaker/job_queue test pattern), a Lock because FastAPI
runs sync endpoints in a threadpool (real concurrency — same reasoning as
load_shed's counter lock).

Honest limits (rule 3-6): in-process state (restart = full buckets; one
process — a multi-worker deploy needs the bucket in Redis, the classic
distributed-rate-limiter upgrade, LLD.md Card 2); the per-key dict grows
with distinct keys, bounded in practice by the api_keys table (O(dozens))
— flagged, not swept.
"""

import threading
import time

# Burst = what one legitimate agent reasoning step plausibly fires;
# sustained = 1 call/sec forever. A client that spreads work out never
# notices the bucket; a tool-looping runaway hits the floor in seconds.
MCP_BUCKET_CAPACITY = 20
MCP_REFILL_PER_SEC = 1.0


class TokenBucket:
    """Per-key token bucket. `try_acquire(key)` -> (allowed, retry_after_s)."""

    def __init__(
        self,
        capacity: int = MCP_BUCKET_CAPACITY,
        refill_per_sec: float = MCP_REFILL_PER_SEC,
        clock=time.monotonic,
    ) -> None:
        if capacity < 1 or refill_per_sec <= 0:
            raise ValueError("capacity >= 1 and refill_per_sec > 0 required")
        self._capacity = float(capacity)
        self._rate = float(refill_per_sec)
        self._clock = clock
        self._lock = threading.Lock()
        # key -> [tokens, last_refill_ts]; created full (a new key has
        # earned no distrust yet — same posture as a fresh rate window).
        self._buckets: dict[str, list[float]] = {}

    def try_acquire(self, key: str) -> tuple[bool, float]:
        """Spend one token for `key`. Returns (True, 0.0) or
        (False, seconds_until_one_token_exists). The retry-after is exact
        arithmetic, not a guess: (1 - tokens) / rate."""
        now = self._clock()
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = self._buckets[key] = [self._capacity, now]
            tokens, last = bucket
            # Lazy refill — monotonic clock, so elapsed is never negative.
            tokens = min(self._capacity, tokens + (now - last) * self._rate)
            if tokens >= 1.0:
                bucket[0] = tokens - 1.0
                bucket[1] = now
                return True, 0.0
            bucket[0] = tokens
            bucket[1] = now
            return False, (1.0 - tokens) / self._rate

    def _reset_for_tests(self) -> None:
        with self._lock:
            self._buckets.clear()


# ONE bucket set shared by every /mcp work call — process-wide on purpose,
# same singleton pattern as load_shed.enrich_shed and the circuit breaker.
mcp_budget = TokenBucket()


def _reset_for_tests() -> None:
    mcp_budget._reset_for_tests()
