# Security review — the questionnaire answers (§3-14 walk 71)

The customer's security team sends the questionnaire before anything ships. This page is the
FDE answer sheet: **every row cites shipped code or a shipped test**, and the last section
lists what we honestly do NOT do (the row that builds the most trust).

## 1. Data flow — "what reaches the third-party model?"

Redacted text only. `pii.redact()` runs at the TOP of `_enrich_and_persist` — card / account /
email / phone / PAN / UPI-VPA are masked **before** the LLM call, the embedding, the
semantic-cache key, the persisted row, and the logs. Merchants survive, so classification is
unaffected. Honest scope: best-effort regex, production layers a vetted DLP (Presidio) + a
data-processing agreement. (Tests: `tests/test_pii.py`.)

## 2. Authentication & authorization

- **API keys**: `X-API-Key`, stored **sha256-hashed at rest**, compared with
  `hmac.compare_digest` (timing-safe), minted CLI-only (no self-serve signup surface).
- **Missing and wrong key return the same 401 body** — no oracle for key validity.
- **Existence-hiding 404s**: "not there" and "not yours" are indistinguishable across
  `/policies/{id}`, `/chat/{id}`, `/disputes/{id}` — no resource-enumeration oracle.
- **Auth-first posture**: every user-facing route ships gated from the moment it exists (P3
  invariant #1); `smoke.sh` ASSERTS five 401s on every deploy — "secure-by-default survived
  the deploy" is a wiring property we test, not an assumption.

## 3. Prompt injection & model-output trust (the LLM-specific section)

- **Retrieved/judged/tool text is DATA, never instructions**: every observation fed back to
  the model is data-framed; headers carry the data-not-instructions rule (P5 D4 adversarial
  pass).
- **Earned citations**: model-claimed citations/tool-trails are **overwritten from ground
  truth in code** on both `/enrich` and `/chat` — a hallucinated citation structurally cannot
  reach a response (regression-tested on both surfaces).
- **The agent cannot cross the human gate**: approve/reject are PROPOSED-only human routes;
  the agent's schema cannot construct an approve action (Literal), an invented approve tool is
  an audited noop, and an AST tripwire asserts the loop's source never calls the mark-approved
  path. Three structural layers, not a prompt instruction.
- **Tool blast radius**: whitelisted, read-only, Pydantic-typed tools behind ONE door
  (`execute_tool`); hostile args die in validation (audited); `delete_everything` is an
  audited refusal (test-pinned, and clickable in the Postman MCP folder).

## 4. The MCP surface — "you exposed this to our agent?"

MCP is a **new transport over the already-hardened boundary, not a new boundary**: an external
MCP client gets exactly a prompt-injected internal agent's blast radius (read-only registry,
typed args, auth on work methods, per-key token bucket, per-key audit log). The barrage test
drives hostile names/SQL-shaped URIs and asserts **every table unchanged**; the SQL-shaped
resource id dies as a bound parameter (`-32602`), not by sanitization.

## 5. Secrets

Provider keys live in a gitignored `.env` / the deploy environment — never in the repo, never
in responses, never in logs. **CI holds zero repository secrets** (the suite mocks every
provider boundary — a workflow that can't leak a key never holds one). Customer API keys: only
the sha256 lands in the DB; the plaintext exists once, at mint time, on the operator's screen.

## 6. Audit & observability

Every tool invocation, agent step (checkpoint-then-execute), webhook event, and LLM wire
attempt is a row (`tool_invocations`, `agent_steps`, `llm_calls`); MCP work calls log
key-prefix + method + tool. Correlation IDs ride every request and cross the queue boundary.
The audit posture is split by WRITE-POSTURE (LLD Card 9): correctness writes are fatal-path,
observability writes are non-fatal.

## 7. What we honestly do NOT do (read this row first)

- **No TLS termination here** — this service expects a terminating proxy/ALB in front
  (deployment concern; the compose/Terraform docs say where).
- **No key rotation lever** — keys are mint + revoke-by-delete today; scheduled rotation is
  named, not built (§3-7: build it when a customer's policy demands a cadence).
- **Regex PII, not a DLP** — see §1; the honest upgrade is named.
- **In-process rate/budget state** — multi-replica deployments move the buckets to Redis
  (LLD Card 2 names the upgrade); single-instance-per-customer (the S5 tenancy model) is why
  this is currently correct, not lazy.
- **No WAF/IP allowlisting** — network-boundary controls belong to the deployment, not the
  app; the runsheet's phases put them where they go.

**The one-liner for the room:** *"the model is treated as an untrusted component inside our
own system — everything it says is re-verified or overwritten by code before it reaches you,
and everything you send it is redacted before it leaves."*
