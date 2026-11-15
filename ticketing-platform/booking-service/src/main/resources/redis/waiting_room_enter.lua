-- §3-14 walk 43 — virtual waiting room: the ENTER step, atomic.
--
-- Same reasoning as rate_limit_token_bucket.lua: the whole
-- read-assign-judge sequence runs single-threaded inside Redis, so two
-- concurrent enters from the SAME client can never claim two queue
-- numbers (the SETNX-then-INCR race a client-side version would have),
-- and an enter racing the releaser's head bump reads a consistent head.
--
-- KEYS[1] = wr:pos:<clientKey>   this client's assigned queue number
-- KEYS[2] = wr:tail              last assigned number (global counter)
-- KEYS[3] = wr:head              admitted-up-to number (releaser bumps)
-- KEYS[4] = wr:pass:<clientKey>  the admission pass the booking filter checks
-- ARGV[1] = position TTL ms      (abandoned entrants evaporate)
-- ARGV[2] = pass TTL ms          (admission window to finish booking)
--
-- Returns {admitted(0|1), ahead_of_me}
local pos = redis.call('GET', KEYS[1])
if not pos then
    pos = redis.call('INCR', KEYS[2])
    redis.call('SET', KEYS[1], pos, 'PX', tonumber(ARGV[1]))
end
pos = tonumber(pos)
local head = tonumber(redis.call('GET', KEYS[3]) or '0')
if pos <= head then
    redis.call('SET', KEYS[4], '1', 'PX', tonumber(ARGV[2]))
    redis.call('DEL', KEYS[1])
    return {1, 0}
end
return {0, pos - head}
