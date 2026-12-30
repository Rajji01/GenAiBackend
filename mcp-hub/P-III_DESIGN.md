# P-III — MCP Integration Hub: Phase 0 design freeze (walk 162, 2026-12-30)

> GOAL.md P-III: a production MCP server SUITE over real systems — the ticketing platform
> (tools + resources) plus at least one external system — with per-key auth + budgets +
> audit, agent skills packaged on top, and a live Claude-Desktop drill. The narration MCP
> server (hand-rolled core, §3H) graduates to the real SDK transport here.

## 0. What the ecosystem looks like right now (walk-162 research, Dec 2026)

- **The 2026-07-28 spec revision** is the largest since launch: a **stateless protocol
  core**, multi-round-trip requests, header-based routing, **cacheable list results**,
  authorization hardening (SEP-2468: validate `iss` in authorization responses — the OAuth
  mix-up fix), and a formal extensions framework. Releases now land on a fixed
  **March/September cadence** (next: 2027-03-30) — the protocol is a moving target by POLICY.
- **Security reality:** thousands of MCP servers sit exposed on the public internet, hundreds
  with no auth at all; the official registry itself has shipped advisories (ownership-check
  skip, replayable OIDC tokens). **Tool poisoning** — malicious instructions hidden in a
  tool's description, parameters or RESULTS — is now an OWASP-named threat class.
- **The practitioner consensus:** prompt-level defenses are not a security model; layer
  controls; the protocol deliberately leaves credential management, authorization granularity
  and audit logging to the implementer. **That gap is exactly what this project ships.**

## 1. The ten frozen decisions

1. **Real SDK, because the protocol now has a release calendar.** The hand-rolled narration
   core (§3H) was the right way to LEARN the protocol; it is the wrong way to TRACK a spec
   that re-releases every six months (stateless core, MRTR, header routing — all since we
   hand-rolled). The hub uses the official Python SDK (`mcp`, FastMCP server API); the
   hand-rolled server stays in narration as the "I know what's under the SDK" story.
2. **One hub process, N backends — a gateway, not a server farm.** Toolsets are namespaced
   per backend (`ticketing.*`, `evalops.*`, `web.*`). The hub owns the cross-cutting layer
   (auth, budgets, audit, framing); backends stay dumb. This is the FDE shape: the customer
   has N systems and wants ONE governed door for agents.
3. **Backends behind Protocols, fixtures in CI.** `TicketingBackend` (HTTP to the Java
   services), `EvalOpsBackend` (library calls), `WebSearchBackend` (the keyless ladder —
   the "external system" of the GOAL). Each has a fixture twin; the suite is zero-network,
   zero-secret; live ticketing drills are Docker-gated and honestly labeled.
4. **Read-only v1; writes are a NAMED rung, not a missing feature.** Every v1 tool is a
   read (seat availability, booking/payment status, notification feed, evalops history/gate
   results, web search). The write rung (create-booking with client-minted idempotency key +
   per-tool budget + confirm pattern) is designed here, shipped only after the read hub has
   its audit story proven — blast-radius discipline (narration MCP's read-only barrage
   precedent).
5. **Tool poisoning answered structurally.** All tool descriptions are OURS: static, in
   code, reviewed — never fetched from a backend. Everything a BACKEND returns is data-framed
   (`frame_untrusted`, closing-marker neutralization) before it can enter any result. A
   federated third-party server's descriptions would be checksum-pinned at registration —
   named for v2, not built (§3-7).
6. **Auth = per-key (hashed at rest, timing-safe), budgets = per-key token buckets, audit =
   per-call rows.** The P3/walk-8/P5 patterns lifted as the hub's spine — this is precisely
   the "left to the implementer" gap the research names. OAuth/`iss` validation (SEP-2468) is
   the multi-tenant rung, named with its spec reference; v1 posture is instance-per-customer
   (FDE S5 tenancy honesty).
7. **Stateless core, cacheable menus.** No per-session server state beyond the DB (audit +
   budgets); `tools/list` renders FROM the registry so menu and enforcement cannot drift
   (narration D2), and list results are stable/cacheable per the 2026 spec's direction.
8. **Errors outward = class name only.** Backend error messages are untrusted bytes (house
   rule); the audit row keeps the detail, the wire gets the class.
9. **EvalOps customer #3.** Golden-gated in CI: menu rendering, role/budget refusal shapes,
   framing invariants, poisoned-result neutralization. Fail-closed `evalops gate` steps, zero
   secrets — same muscle as deep-research's citations/conflicts gates.
10. **Agent skills ship ON the hub.** Packaged multi-tool workflows as skill documents
    (e.g. "triage a stuck booking": status → payment state → notification feed → outbox lag),
    stored as MCP resources + prompts — the Anthropic-FDE "agent skills in production" shape.
    The skill is documentation AND product: it teaches an agent the governed path.

## 2. Architecture

```
agent client (Claude Desktop / any MCP client)
        │  stdio or streamable-http (SDK transport)
        ▼
┌──────────────── mcp-hub (one process) ────────────────┐
│ auth (per-key, hashed)  →  budget (token bucket/key)  │
│    →  registry dispatch (one door, namespaced)        │
│    →  backend Protocol call                           │
│    →  frame_untrusted(result)  →  audit row           │
└───────┬──────────────────┬──────────────────┬─────────┘
        ▼                  ▼                  ▼
  TicketingBackend   EvalOpsBackend    WebSearchBackend
  (HTTP :8081-:8084) (library, DB)     (DDG lite→GNews ladder)
```

## 3. Phases

| Phase | Ships | Proof |
|---|---|---|
| **P0** | this design freeze | — |
| **P1** | SDK server skeleton: registry-rendered `tools/list`, one door dispatch, fixture backends, per-key auth + bucket + audit tables | zero-network suite + day-1 CI |
| **P2** | ticketing read toolset (availability / booking / payment / notifications) | fixtures in CI; live drill vs the running Java stack (Docker-gated, honest) |
| **P3** | evalops toolset (history / latest gate verdicts) + web-search toolset (the external system) | live `check-providers`-style drill, no LLM |
| **P4** | hardening: poisoned-result neutralization barrage, budget refusal shapes, class-name-only errors | barrage tests (narration D2's read-only barrage, hub edition) |
| **P5** | EvalOps goldens + fail-closed CI gates (customer #3) | `evalops gate` live PASS |
| **P6** | agent skills (resources + prompts) + runsheet | HOW_TO_RUN section |
| **P7** | live legs **[Rajat]**: Claude Desktop connect drill, live ticketing stack drill | transcript in LAB |

## 4. Honesty ledger (what v1 deliberately is NOT)

- **Not multi-tenant OAuth** — per-key auth under the instance-per-customer posture; the
  OAuth/`iss` rung is named with SEP-2468, built when a second tenant exists.
- **Not a public registry entry** — the official registry has its own advisories; publishing
  there is a separate decision (PUBLISH.md-style runsheet when it comes).
- **No writes in v1** — the write rung is designed (decision #4) and deferred on purpose.
- **No JS/browser tools, no arbitrary fetch** — web toolset = the keyless search ladder only;
  `fetch_url` through the hub would need the deep-research budget treatment first.

## 5. [Claude] / [Rajat] boundary

[Claude] authors everything through P6 (code, fixtures, goldens, CI, skills, runsheet).
[Rajat] owns P7: the live Claude-Desktop connection drill, the live Java-stack drill, and
any decision to expose the hub beyond localhost.
