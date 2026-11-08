-- Per-client token bucket, executed ATOMICALLY inside Redis (§3-14 Redis walk).
--
-- Why a Lua script and not GET + SET from Java: the read-refill-spend
-- sequence is a classic read-modify-write race — two replicas reading
-- tokens=1 concurrently would BOTH admit their request. Redis runs a Lua
-- script single-threaded and uninterrupted, so the whole sequence is one
-- atomic step, no locks needed. This is the distributed upgrade of
-- narration's in-process token_bucket.py (same lazy-refill arithmetic).
--
-- Whose clock: REDIS's (TIME), not the caller's — N service replicas have
-- N skewed wall clocks, the bucket needs exactly one. Same decision as the
-- scheduler_locks lease table using the DB's now().
--
-- KEYS[1] = bucket key (rl:bookings:<client>)
-- ARGV[1] = capacity (burst), ARGV[2] = refill tokens/second
-- Returns {allowed (1/0), tokens_after (string — keeps the fraction)}

local capacity = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])

local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2]) / 1000000

local state = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(state[1])
local ts = tonumber(state[2])
if tokens == nil or ts == nil then
  -- First sighting of this client: bucket starts FULL (honest burst).
  tokens = capacity
  ts = now
end

-- Lazy refill: no background job, the elapsed time IS the refill.
tokens = math.min(capacity, tokens + (now - ts) * rate)

local allowed = 0
if tokens >= 1 then
  tokens = tokens - 1
  allowed = 1
end

redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', now)
-- Idle buckets self-clean: once a client stops calling, the key expires
-- after it would have fully refilled anyway (plus slack) — no janitor.
redis.call('EXPIRE', KEYS[1], math.ceil(capacity / rate) * 2 + 60)

return {allowed, tostring(tokens)}
