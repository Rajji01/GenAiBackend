# RUNBOOK — mcp-hub (the 3am one-pager)

**Who reads this:** whoever gets paged when "the agent's tools stopped working".
**Ground rule:** the hub audits EVERY outcome — successes, refusals, budget denials — so the
audit table is the session record. Step 1 is reading it, not restarting the server. Every
check below is a copy-paste command; this file lives in git next to the code.

All commands run from `mcp-hub/`.

## First 3 minutes

```bash
uv run hub audit --summary       # 0. one-glance: counts by outcome/tool + per-key refusal rate
uv run hub audit --limit 20      # 1. THE record: every call, every refusal, per key
uv run hub menu                  # 2. what tools the registry actually serves right now
uv run hub check-backends        # 3. FREE drill: which backend is GREEN / DEGRADED
```

A hub can look healthy from the outside while refusing half its calls — `--summary`'s
per-key `refusal_rate` is where that silent-failure class shows up first.

## Symptom → check → action

| # | Symptom | Check (shipped) | Action |
|---|---|---|---|
| 1 | Server won't boot | Is `MCP_HUB_KEY` set and valid? | Boot REFUSES without a valid key by design. `uv run hub keys create --label <name>` then export it. Never run keyless "just to test". |
| 2 | Client gets "unknown tool" | `hub menu` — is the tool name exactly there? | The refusal names the REAL menu. Client-side typo or a poisoned instruction inventing tools. Check `audit` — unknown-name calls are logged AND burn zero budget. |
| 3 | Client gets RATE_LIMITED | `audit` — that key's recent volume | Per-key token bucket (burst + sustained). Retry-After is exact arithmetic, not a guess. A greedy client starves only itself — give noisy clients their OWN key instead of raising the bucket. |
| 4 | Tool returns DEGRADED / backend error | `check-backends` | Named per backend: ticketing = is the Java stack up? (HTTP to real routes); evalops = path-dep library (is the venv synced?); web = keyless ladder (challenge pages walk down rungs). The hub stays up when a backend is down — that's the design, not an outage. |
| 5 | Error text is just a class name ("KeyError") | — | Deliberate: backend/provider messages are untrusted bytes; only the exception class crosses the boundary. Class + backend from `audit` = the diagnosis. |
| 6 | "Is someone attacking us?" | `audit` — refusals by key: hostile names, SQL-shaped args, unknown-name sprays | All refused-and-audited with tables unchanged (barrage-pinned). Sprays burn ZERO bucket tokens (ladder order: menu check before budget). Revoke = delete the key row; audit history stays. |
| 7 | Agent behaves oddly after reading a tool result | — | Every backend byte is framed (closing-marker neutralized) and OUR tool descriptions are static — a poisoned RESULT can't rewrite the menu. If an agent still misbehaves, the problem is its OWN prompt, not the hub. |
| 8 | CI gate FAIL (`evalops gate`) | Gate output names the failing golden | Refusal text is a machine-readable surface AGENTS parse — drift is CI-blocking on purpose. Fix the drift or change goldens WITH the contract change, never to get green. |
| 9 | Claude Desktop can't see the hub | README's Claude-Desktop runsheet | Config path/JSON shape, absolute `uv` path, env key present. `menu` proving 6 tools locally means the hub is fine — the gap is client config. |
| 10 | Menu looks different between clients | `hub menu` twice — byte-identical? | Menu render is byte-deterministic (test-pinned). If two clients disagree, one is caching — drift on a cacheable list is the confused-deputy gap, so restart the CLIENT. |

## What this hub will NOT do (don't hunt ghosts)

- **Read-only v1** — there are NO write tools; "the agent changed data through the hub" cannot be true. The write rung is designed-and-deferred.
- **No auto key rotation / expiry** — revocation is manual (delete the key). Named gap, not a bug.
- **Discovery (`tools/list`) is unmetered** — only work methods pass the bucket.
- **It never retries a backend for you** — one call, one outcome, one audit row.
- **Skills are static reviewed strings** — a skill cannot acquire new instructions at runtime.

## Escalation packet

`audit --limit 50` + `check-backends` output + the key name involved + the gate name if CI
is red. The audit table is complete by construction — every outcome, including refusals.
