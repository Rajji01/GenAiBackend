# MCP Integration Hub (GOAL P-III)

> One governed MCP door over N backends — ticketing (Java stack) + EvalOps + keyless web
> search — with per-key auth (hashed at rest), per-key token-bucket budgets, a per-call
> audit log, and a structural tool-poisoning defense. **Read-only v1 by design.**
> Design paper: `P-III_DESIGN.md`. Walk notes: `HUB_LAB.html`.

**Why this exists (Dec-2026 research):** the MCP spec now ships on a March/September cadence
(2026-07-28: stateless core, MRTR, header routing) and deliberately leaves credential
management, authorization granularity and audit to the implementer — while thousands of
no-auth MCP servers sit exposed and tool poisoning is an OWASP-named threat. The hub ships
exactly that left-to-the-implementer layer.

## Build log

- **Walk 162 (2026-12-30)** — Phase 0 design freeze: `P-III_DESIGN.md` (10 frozen decisions:
  real SDK on the spec cadence; one-hub-N-backends gateway; Protocols + fixtures = zero-network
  CI; read-only v1, write = named rung; static OUR descriptions + frame every backend byte;
  per-key auth/buckets/audit; stateless core + registry-rendered menus; class-name-only
  errors; EvalOps customer #3; agent skills ON the hub) + `HUB_LAB.html`.
- **Walk 163 (2026-12-30)** — Phase 1 skeleton SHIPPED: governed core (`registry.py` one-door
  dispatch with the cheapest-first ladder menu → args → budget → backend; `db.py` keys hashed
  at rest + audit rows for EVERY outcome; `bucket.py` per-key token buckets, injectable clock;
  `framing.py` closing-marker neutralization) + SDK layer (`server.py`, FastMCP, lazy import —
  the core never depends on protocol churn; refuses to boot without a valid `MCP_HUB_KEY`) +
  CLI (`serve` / `keys create` / `audit` / `menu`, all FREE) + fixture backends + day-1 CI
  (`ci-mcp-hub.yml`, zero secrets). Poisoned-RESULT escape pinned by test (hostile payload
  carrying our closing tag → exactly one real closing marker).

- **Walk 164 (2026-12-30)** — Phase 2 live ticketing backend: `live_backends.py`
  (`LiveTicketing` over HTTP to the real Java stack, env-override `HUB_*_URL`, injectable
  `get_json` seam = zero-network tests) + `HUB_BACKENDS=live` flip on `hub serve` (default
  stays fixtures — Card-8: new path defaults old behavior) + `hub check-backends` (FREE
  actuator drill, down = class name only, exit 1 = DEGRADED). **Honest catch:** P1's
  `ticketing_notifications(limit)` invented a "recent feed" the real service doesn't have —
  the feed is booking-scoped (`/notifications/booking/{id}`); the TOOL contract was changed
  to match reality (never mint fake surface area). **20/20 green.**

- **Walk 165 (2026-12-30)** — Phase 3 evalops + web live backends: `LiveEvalOps` reads the
  EvalOps DB via its LIBRARY (uv path dependency — schema knowledge stays in evalops's code;
  becomes a PyPI pin post-publish) + `LadderWebSearch` (per-project COPY of the proven keyless
  stack: DDG lite → GNews RSS, certifi TLS; third copy in the repo by the no-shared-libs rule).
  `HUB_BACKENDS=live` now wires all THREE backends real. **Live drill: 5 real hits, first =
  modelcontextprotocol.io.** **25/25 green.**

- **Walk 166 (2026-12-30)** — Phase 4 hardening barrage: hostile names (SQL-shaped, traversal,
  case/space variants) all refused + ALL audited + tables unchanged; **unknown-name spray burns
  zero bucket tokens** (menu check sits before the bucket — ladder-order proof); SQL-shaped
  string arg reaches the backend as DATA and leaks only `KeyError`; poisoned RESULTS framed on
  all 6 tools (exactly one real closing marker each); menu render byte-deterministic +
  description hygiene (single-line, `Read-only:`-prefixed, no frame markers). **30/30.**

- **Walk 167 (2026-12-30)** — Phase 5 EvalOps customer #3: `eval/evalops/` bridge (hub src on
  sys.path, runs in the evalops venv — fresh in-memory hub per case = golden determinism) +
  refusal-contract dataset (6 cases: every refusal rung's exact shape — these are
  machine-readable surfaces an AGENT parses, not decoration) + framing-arithmetic dataset
  (3 cases: exactly one real closing marker, always). **Both gates live-drilled GATE: PASS**,
  wired fail-closed into `ci-mcp-hub.yml`.

- **Walk 168 (2026-12-30)** — Phase 6 agent skills ON the hub: `skills.py` — three governed-path
  playbooks (`triage-stuck-booking` walks the saga in order and names what self-heals;
  `verify-before-you-advise` makes eval history a runtime decision input; `grounded-web-brief`
  pins budget + cite-only-returned-URLs), served as `skill://` MCP resources. Skills are STATIC
  strings in reviewed code — the tool-poisoning rule applied to every instruction channel.
  Test pins that skills reference only REAL registry tools (a skill naming a ghost tool teaches
  the agent to fail). **33/33; real server list_resources/read_resource drilled.**
- **Walk 180 (2026-12-31)** — **`RUNBOOK.md`**: the 3am one-pager (GOAL §6 DoD item-5 gap
  closed). 10 symptom→check→action rows, every check a shipped CLI verb (verified against
  `cli.py` before writing). Step 1 = read the audit table (every outcome is a row, refusals
  included), not restart the server; "are we under attack?" answered by row 6 (refused+audited,
  tables unchanged, zero bucket burn on sprays); will-NOT-do list kills the ghost hunts
  (read-only v1 = "the agent changed data" is structurally false).
- **Walk 182 (2026-12-31)** — **`hub audit --summary`**: the silent-failure dashboard
  (GOAL §6 polish queue (b)). Pure `db.audit_summary()` aggregate — counts by outcome/tool +
  per-key `refusal_rate` — because a hub can look healthy while refusing half its calls
  (Dec-2026 agent-ops finding: silent failures are the top risk). Policy refusals
  (`refused_*`) counted apart from `backend_error` (the backend being sick is not the caller
  being refused). Honest empty state (`total: 0`, no fake rates). **36/36 (3 new, first-run).**

## Run it

```bash
cd mcp-hub
uv sync && uv run pytest -q     # zero network, fixture backends
uv run hub menu                 # FREE: registry-rendered tool menu (JSON schemas)
uv run hub keys create --label me   # mint a key (raw shown ONCE)
uv run hub audit                # FREE: per-call audit tail
MCP_HUB_KEY=<raw> uv run hub serve  # stdio MCP server (Claude Desktop config points here)
uv run hub check-backends       # FREE: actuator health of the live Java stack (exit 1 = down)
HUB_BACKENDS=live MCP_HUB_KEY=<raw> uv run hub serve   # real ticketing stack behind the tools
# EvalOps gates (customer #3) — refusal + framing contracts, fail-closed:
uv run --project ../evalops evalops gate --config eval/evalops/gate_refusals.json
uv run --project ../evalops evalops gate --config eval/evalops/gate_framing.json
```

## Claude Desktop runsheet ([Rajat]'s P7 drill)

1. `uv run hub keys create --label desktop` → copy the raw key (shown once).
2. Add to `claude_desktop_config.json` (Claude Desktop → Settings → Developer → Edit Config):

```json
{
  "mcpServers": {
    "genai-hub": {
      "command": "uv",
      "args": ["run", "--project", "C:/Users/prern/Downloads/mine/cd/GenAiBackend/mcp-hub", "hub", "serve"],
      "env": { "MCP_HUB_KEY": "<the raw key>" }
    }
  }
}
```

3. Restart Claude Desktop → the 6 tools + 3 `skill://` resources appear.
4. Drill: ask it to "triage booking demo-1 using the triage skill" (fixtures answer);
   with the Java stack up, add `"HUB_BACKENDS": "live"` to `env` and repeat on a real booking.
5. Proof of governance: `uv run hub audit` shows every call the agent made, including refusals.

## Honest boundaries (v1)

- Read-only toolset; the write rung (create-booking + idempotency + confirm) is designed,
  deferred on purpose.
- P1 backends are fixtures; live Ticketing (HTTP) / EvalOps (library) / web-search (keyless
  ladder) land in P2/P3 behind the same Protocols.
- stdio transport resolves ONE key at startup (local single-user channel); per-request keys
  arrive with the streamable-http rung.
