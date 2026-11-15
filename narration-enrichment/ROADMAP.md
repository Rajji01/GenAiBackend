# Narration Enrichment — Track Roadmap (Python / GenAI)

> **What this is:** the ordered plan for the GenAI track (`narration-enrichment/`)
> — where we've been, exactly where we are, what's next. Complements the master
> `Jarvis_GenAI_Path.md` at repo root (which is generic P1-P8 strategy);
> this file is the *implementation-level* roadmap with commit refs + day-by-day
> plans for the next project.
>
> **For a fresh agent:** if you're picking this track up cold, read in this
> order — repo-root `AGENTS.md` → `FILE_GUIDE.md` → `Jarvis_GenAI_Path.md`
> (strategy) → this file (execution) → `narration-enrichment/README.md`
> (build log) → `narration-enrichment/NARRATION_LAB.html` (deep concepts).

---

## Status snapshot

| | |
|---|---|
| **P1 — Transaction Enrichment API** | ✅ **DONE** (Weeks 1–4, last commit `20cb3c6`) |
| **Current position** | **P2–P7 + Hardening + MCP (§3H) + §3-12/§3-14 self-walk features code-side DONE — 468 tests MEASURED green, and since 2026-11-14 run on every push by `narration-ci` (first run GREEN)** |
| **Next work unit** | **P8 ✅ code-side DONE (D1–D5, §3I) → the P1–P8 roadmap is code-side COMPLETE. Next walks: post-roadmap techniques + features (owner's call, §3-14) — e.g. SSE streaming on /chat (GENAI.md backlog).** Rajat's open legs (now ONE ordered list: `P8_DEPLOY.md`): P4 live-SQS, P5 tool-eval, P6 dispute-eval, chaos drill, P7 recall@k + 2nd vendor key + AWS half, **MCP real-transport (`pip install mcp` + FastMCP) + live Claude-Desktop drill + per-key MCP budget**, Spring AI port. |
| **Anchor stack** | FastAPI + Pydantic + Instructor + Gemini + SQLite + pytest |
| **AWS touchpoint so far** | none — deliberate. First touch lands in P2 (S3 for policy docs) |

**P1 recap in one line:** a `POST /enrich` endpoint that turns messy bank
narrations into schema-valid structured JSON, wrapped in production-grade
resilience (retry-with-backoff, in-process rate limiter, correlation IDs,
degrade-not-fail RAG on past narrations, live-verified eval loop). 68 tests,
no network in test suite, LLM + embedding calls mocked at the boundary.

**Non-negotiable rule for this track** (same as ticketing): **live
verification, no cherry-picking.** Every phase claims a capability only
after it's proven against a real Gemini call, real SQLite, real HTTP.

---

## Table of contents

1. [The P1-P8 map](#1-the-p1-p8-map)
2. [P1 build log — what actually shipped](#2-p1-build-log--what-actually-shipped)
3. [P2 daily plan — Transaction + policy RAG](#3-p2-daily-plan--transaction--policy-rag)
3b. [P3 daily plan — Knowledge assistant](#3b-p3-daily-plan--knowledge-assistant)
3c. [P4 daily plan — Async doc-processing pipeline](#3c-p4-daily-plan--async-doc-processing-pipeline)
3d. [P5 daily plan — Tool-calling assistant](#3d-p5-daily-plan--tool-calling-assistant)
3e. [P6 daily plan — Agentic workflow (transaction disputes)](#3e-p6-daily-plan--agentic-workflow-transaction-disputes)
3f. [Hardening arc (P5.5) — Netflix-class prod failure modes](#3f-hardening-arc-p55--netflix-class-prod-failure-modes)
3g. [P7 daily plan — Multi-model platform](#3g-p7-daily-plan--multi-model-platform)
3i. [P8 — Capstone: assembly, CI/CD, the delivery story](#3i-p8--capstone-assembly-cicd-the-delivery-story)
4. [P4-P8 outline (from Jarvis_GenAI_Path.md)](#4-p4-p8-outline)
5. [Companion files — which is which](#5-companion-files)
6. [How to use this file](#6-how-to-use-this-file)

---

## 1. The P1-P8 map

Copied verbatim from `Jarvis_GenAI_Path.md` (the master plan) with a
"where you are now" marker overlaid:

| # | Project | New capability | AWS | Microservices | Status |
|---|---------|----------------|-----|---------------|--------|
| P1 | Transaction Enrichment API | Structured output | — | Modular monolith | ✅ **DONE** |
| P2 | Transaction + policy RAG | Embeddings, retrieval, citations | S3 (docs) | Modular monolith | ✅ **DONE** |
| P3 | Knowledge assistant | Auth, memory, eval pipeline | S3 | Modular monolith | ✅ **DONE** |
| **P4** | **Async doc-processing pipeline** | **Event-driven, idempotency, retries** | **SQS, S3, ECS/Lambda, CloudWatch** | **API + Worker split** | ✅ **code-side DONE** (live-SQS leg = Rajat's) |
| P5 | Tool-calling assistant | Tool loop + guardrails | SQS | API + Worker | ✅ **code-side DONE** (live eval + Spring port = Rajat's) |
| P6 | Agentic workflow (dispute/recon) | Agent loop + "when NOT to agent" | as needed | multi-service | future |
| P7 | Multi-model platform | Routing, fallback, cost/latency, observability | ECS/EKS, RDS+pgvector, Secrets Mgr, API GW, IAM | gateway + provider + retrieval services | ✅ **code-side DONE** (live legs + AWS half = Rajat's) |
| P8 | Capstone platform | Full prod system | full | full | future |

**Rule from the master plan:** don't advance to P(N+1) until P(N)'s
Definition of Done ticks. For P1 that was: schema-valid JSON on sample
txns, clean errors on LLM fail/timeout, key from env, happy + failure
tests, README + `.env.example`, pushed. All green as of `20cb3c6`.

---

## 2. P1 build log — what actually shipped

Compact form of `README.md` §"The week, day by day" and §"Week 2/3/4".
Read the README for the prose story; this table exists so a fresh agent
can find commits and files fast.

### Week 1 — the base service

| Day | Built | Files | Commit |
|---|---|---|---|
| 1 | Raw Gemini SDK call + token accounting (found "thinking tokens eat max_output_tokens" gotcha) | `day1_raw_call.py` | `4cb3d86` |
| 2 | Deliberately broken naive `json.loads()` — 3 real failure shapes reproduced (markdown fence, string-not-float, nested object) | `day2_naive_json.py` | `4cb3d86` |
| 3 | Instructor + Pydantic `TransactionEnrichment` — same casual prompt, now schema-valid | `day3_structured_output.py`, `models.py` | `4cb3d86` |
| 4 | FastAPI service: `POST /enrich`, config-driven timeout/retries, HTTP-level timeout on the client not the route | `main.py`, `service.py`, `config.py` | `4cb3d86` |
| 5 | pytest — unit against schema + integration against real FastAPI with LLM mocked | `tests/test_models.py`, `tests/test_api.py` | `4cb3d86` |
| Wknd | Dockerfile (`ghcr.io/astral-sh/uv`) + docker-compose with healthcheck, verified `docker compose ps` shows `healthy` | `Dockerfile`, `docker-compose.yml` | `4cb3d86` |

### Week 2 — reliability + persistence

- **Phase 1 — Evaluation** (`eval/`): 12-example golden dataset, `run_eval.py`
  reports per-field accuracy + separately the call-failure rate. Uncovered
  live: 5 rpm cap, **20 rpd cap**, and default 10s timeout too tight
  (33% timeout rate) → raised to 20s.
- **Phase 2 — Batch + persistence** (`db.py`): `POST /enrich/batch` (up to
  50, each item isolated), `GET /enrichments`, SQLite repository. Caught
  the "SQLite in-memory tables invisible across pool connections" trap →
  fixed with `StaticPool`. Volume mount added after realizing compose
  file would wipe DB on `down`.
- **Phase 3 — Retry-with-backoff** (`tenacity` in `service.py`): only for
  the exact transient codes hit live (429/503/504), deliberately separate
  from Instructor's own retry which handles bad *shape*, not a failed *call*.
- Commit: `7b92cbe`.

### Week 3 — a real bug + RAG

- **Day 1 bug from a live eval run** (`516ccce`): `InstructorRetryException`
  wraps *every* underlying failure. Exhausted 503s were being reported to
  callers as misleading 422s. Fix: inspect `exc.__cause__` before choosing
  status code. Test built around the actual wrapped-exception shape
  (mocked `_raw_client.models.generate_content`, not `_client.create`).
- **RAG for consistency** (`rag.py`, commit `8fea40d`): embed every
  narration (`gemini-embedding-001`, 256 dims), store vector on the
  Phase-2 row, cosine-similarity retrieve top-3 (floor 0.70), fold into
  prompt as few-shot context. Uses `task_type` asymmetry
  (`RETRIEVAL_DOCUMENT` stored, `RETRIEVAL_QUERY` searched). Live-proved
  end-to-end: seeded a past "UBER TRIP" as `category="transfer"`, fresh
  identical narration flipped from `"other"` (RAG-less) → `"transfer"`.
  RAG degrades-not-fails: embedding failure logs + falls back to
  `context=None`, `/enrich` still returns 200.

### Week 4 — rate limiter + correlation IDs + `/stats`

- **Rate limiter** (`rate_limiter.py`, commit `4899753`): sliding-window
  over the exact live-measured caps (5/min, 20/day). Checked in-process
  *before* the generative call — cheaper and more honest than waiting for
  the provider's own 429. Injectable `time_fn` so tests prove window
  reset without a real 60-second sleep. 8 new tests.
- **Correlation IDs** (`correlation.py`, commit `3f8985d`): Python
  equivalent of the ticketing `CorrelationIdFilter`. Uses
  `contextvars.ContextVar` (per-Task isolation, no `finally { remove() }`
  needed the way Java's `MDC` does). **Bug caught live in this work
  itself:** filter attached via `Logger.addFilter()` silently never runs —
  `Logger.filter()` is only invoked by the logger that *originates* a
  record; propagation to ancestors calls their *handlers*, bypassing the
  ancestor's own filter. Fixed by attaching to the handler
  (`handler.addFilter(...)`). Pinned by two regression tests using an
  *isolated* logger tree (real root already carried the fix — would have
  masked the bug being tested for).
- **`/stats`** (commit `20cb3c6`): DB aggregation (total, avg confidence,
  category breakdown via `GROUP BY`) + read-only peek at rate-limiter
  headroom (`RateLimiter.remaining()` — non-mutating, no slot consumed).
  Empty-table returns `null` not a misleading `0.0`. 9 new tests.

**P1 test count check (last commit `20cb3c6`):** 68 tests green, no
network calls in the suite, LLM + embedding boundaries mocked, DB is
in-memory SQLite via `StaticPool`.

---

## 3. P2 daily plan — Transaction + policy RAG

**Goal:** move from *self-retrieval* (past narrations, P1 Week 3) to
*document-retrieval* — feed the `/enrich` prompt with the relevant
excerpts from a corpus of bank / merchant / category policy documents.
First genuine RAG-over-documents build.

**Design paper:** `P2_DESIGN.md` — read it first. This section is the
day plan; that file is the *why*.

### DoD (Definition of Done)

- [x] `POST /policies/ingest` — upload a policy doc (PDF/txt/md), chunk
      it, embed each chunk, store in a `policy_chunks` table *(Day 3, commit `b72db22`)*
- [x] `/enrich` now retrieves policy chunks alongside past narrations,
      folds both into prompt with distinct labels ("similar past
      classifications" vs "applicable policy excerpts") *(Day 5, this commit)*
- [x] **Citations** — the response schema gains a
      `policy_citations: list[Citation]` field with `doc_id + chunk_id +
      snippet + similarity_score`. Never hallucinated: only chunks
      whose text was actually put in the prompt can be cited *(Day 5 — earned-citations overwrite enforced in `_enrich_and_persist`; regression test `test_llm_provided_citations_are_overwritten_not_appended` proves the LLM cannot smuggle a fake citation past the code)*
- [x] S3-backed storage of the raw documents (first AWS touch on this
      track; SQLite still holds the *chunks + embeddings*) *(Day 4, this commit — bucket creation deferred to user per rule 3-2)*
- [ ] Live-proved end-to-end (like Week 3's RAG proof): seed a policy doc
      that changes classification behavior, run before/after against a
      real narration, capture the difference *(Day 6 — deferred to a
      Rajat-driven live run since it costs Gemini quota; the mocked
      integration test `test_llm_provided_citations_are_overwritten_not_appended`
      encodes the code-side contract in the meantime)*
- [x] Eval golden dataset extended with 5 policy-driven cases *(Day 6, this commit; matching seed docs in `eval/policy_seeds.json`)*
- [x] Tests: chunking is a pure function (unit-test the boundaries) *(Day 2, 13 tests)*,
      retrieval mocks the embedding boundary *(Days 3+5, 27 tests across policy_ingest / policy_api / policy_retrieval)*,
      `/policies/ingest` end-to-end with S3 mocked via `moto` *(Day 4, 11 tests — 128 total, up from 68)*
- [x] `README.md` P2 section + `NARRATION_LAB.html` P2 card *(Day 6 — README got a first-class "Policy RAG (P2)" section; LAB has cards for D2 through D6 plus a "P2 shipped" wrap-up banner)*

### Daily plan (proposal — 6 days across two weekends)

**Day 1 — Design (no code)**
- Write `P2_DESIGN.md`: what a "policy doc" is (concrete examples —
  merchant → category rulebook, subscription-detector heuristics),
  chunking strategy (fixed-size vs semantic — pick + defend), embedding
  model choice (stick with `gemini-embedding-001` for consistency with
  P1 Week 3 RAG), citation contract, S3 vs local-filesystem tradeoff.
- Sequence diagram: `/enrich` request path with policy retrieval woven
  into the existing past-narration retrieval.
- Failure matrix: what happens when S3 is down, embedding is down,
  chunk store is empty, chunk contradicts a past narration.

**Day 2 — Chunker + schema**
- `chunker.py`: pure function `chunk(text, chunk_size, overlap) → list[Chunk]`.
  Unit tests before the API layer touches it.
- SQLAlchemy `PolicyDoc` + `PolicyChunk` models (doc_id, source_uri,
  chunk_id, content, embedding, ingested_at).
- `Citation` Pydantic model + `TransactionEnrichment.policy_citations`
  field.

**Day 3 — Ingest endpoint**
- `POST /policies/ingest`: accepts doc (start with plain text/markdown;
  PDF via `pypdf` if time), stores raw doc, chunks, embeds each chunk
  (batch call to Gemini embed), persists all chunks with vectors.
- Idempotency: same `doc_id` re-ingested = replace, not duplicate.
- Test with real SQLite in-memory + mocked embedding boundary.

**Day 4 — S3 backing**
- Move raw-doc storage from local filesystem to S3
  (`policy-docs/{doc_id}`). Chunks + embeddings stay in SQLite.
- **First AWS touch, and USER-DRIVEN per standing rule §3-3** — Claude
  pairs on `boto3` + config; user creates the actual bucket.
- Tests with `moto` (mock-S3) — no real AWS credentials in CI.

**Day 5 — Retrieval + prompt weaving**
- Extend `rag.py`: `retrieve_policy_chunks(narration, top_k=3, floor=0.65)`
  parallel to the existing `retrieve_past_narrations`.
- Prompt construction in `service.py`: two clearly-labeled blocks
  ("SIMILAR PAST CLASSIFICATIONS" and "APPLICABLE POLICY EXCERPTS")
  fed to Instructor as system-prompt context.
- Response now populates `policy_citations` from ONLY the chunks that
  were actually placed in the prompt. Assertion in the code path, not
  just docs.

**Day 6 — Live proof + eval**
- Seed a policy doc that says "any UBER-prefix narration is
  `transportation`, not `transfer`", ingest it. Run a Uber narration
  before + after — capture the classification flip AND the citation
  pointing to the exact chunk that caused it.
- Extend golden dataset with 5 policy-driven cases. Re-run
  `eval/run_eval.py`; save dated report.
- README + LAB HTML update. Commit. Push (with user OK).

### Concepts to keep tight

- **Chunking is boring on purpose.** Fixed size + overlap first; only
  reach for semantic chunking if the eval shows the boring version
  losing classification accuracy. Same anti-overengineering rule as
  P1's "SQLite over a vector DB".
- **Citations are earned, not decorative.** Only cite chunks that
  actually landed in the prompt. Anything else is a hallucination
  fixed by architecture, not by prompt tweaks.
- **RAG degrades, never fails, the request.** Same rule as P1 Week 3:
  policy retrieval failing = classification runs without policy context,
  not a 500.

---

---

## 3B. P3 daily plan — Knowledge assistant

**Goal:** put a natural-language chat surface over P1's enrichment
history and P2's policy corpus. First auth layer on this track;
first multi-turn conversation memory; first persistent eval history.

**Design paper:** [`P3_DESIGN.md`](P3_DESIGN.md) — read it first.
This section is the day plan; that file is the *why*.

### DoD (Definition of Done)

- [x] `P3_DESIGN.md` shipped as Day 1 deliverable
- [x] `X-API-Key` bearer auth + `api_keys` table + `require_api_key`
      FastAPI dependency + CLI to mint a dev key *(Day 2 — commit
      `5fbe346`; 11 auth tests, full suite 139 green)*
- [x] `chat_sessions` + `chat_turns` tables with FK CASCADE +
      `POST /chat/session`, `POST /chat/{id}/message` (LLM stubbed),
      `GET /chat/{id}`, `DELETE /chat/{id}`, all auth-gated *(Day 3
      — 14 chat_api tests + role CHECK constraint at DB level; full
      suite 153 green)*
- [x] Real LLM chat integration: `chat_service.py` builds the prompt
      from (last-N turns + retrieved enrichments + retrieved policy
      chunks), returns `ChatReply` Pydantic with `cited_*` fields
      populated from GROUND TRUTH — LLM invention overwritten *(Day 4
      — 5 chat_llm tests including LLM-invented-citations regression
      + audit-trail snapshot + memory cap + degrade path; full suite
      158 green)*
- [x] Eval-as-a-system: `eval_runs` + `eval_results` tables + extend
      `run_eval.py` to persist per-run + per-case history + new route
      `GET /eval/history` for trends *(Day 5 — 10 tests including
      atomic write, JOIN-ordered history, pass-rate aggregation,
      cascade delete, and two response modes on one endpoint. Eval
      trigger stays manual on purpose.)*
- [x] Docs closeout: README "Knowledge assistant (P3)" section,
      LAB cards D2–D6 + "P3 shipped" banner, STUDY interview Qs
      (2 easy + 1 conceptual × 5 days), ROADMAP boxes ticked,
      AGENTS §4 synced, memory synced *(Day 6, this commit)*

### Daily plan

**Day 1 — Design (this commit)** — `P3_DESIGN.md` written; ToC 11
sections + 6 interview Qs; every subsequent day's code lands with
its shape justified against this paper.

**Day 2 — Auth first, because everything else depends on it**
- `auth.py`: `hash_key()`, `verify_and_touch(db, raw_key) → key_hash`,
  `require_api_key` FastAPI dependency (401 with SAME generic detail
  on missing and wrong, per §3 of the design).
- `api_keys` SQLAlchemy table.
- `create_api_key.py` — CLI utility: takes a `--label`, prints the
  raw key ONCE, stores only the hash. NOT an HTTP endpoint (per §3
  bootstrap security).
- Tests: unit (hash roundtrip, wrong-key rejected, missing-header
  rejected, `last_used_at` gets touched on success) + integration
  (mount a test route with `Depends(require_api_key)`, prove 401 and
  200 paths).

**Day 3 — Session + turn plumbing, LLM stubbed**
- `chat_sessions` + `chat_turns` SQLAlchemy models with FK CASCADE +
  passive_deletes=True (same pattern as PolicyChunk).
- Repo functions: `create_session`, `get_session_owned_by`,
  `append_turn`, `list_turns`, `delete_session`.
- Routes `POST /chat/session`, `POST /chat/{id}/message` (returns a
  deterministic echo answer that PROVES the memory-plumbing works
  before LLM cost/flakiness is added), `GET /chat/{id}`,
  `DELETE /chat/{id}`. All four auth-gated.
- Tests: session ownership check (session belonging to a different
  key returns 404 not 403 per §8), memory-cap default N=6 exposed,
  concurrent-session isolation, cascade-on-delete.

**Day 4 — Real LLM chat integration + grounding + earned citations**
- `chat_service.py`: `answer_message(db, session_id, message) →
  ChatReply`. Builds prompt from `last N turns` + `retrieve_similar
  enrichments` + `retrieve_policy_chunks`. Calls Instructor. **Overwrites
  `cited_*` from retrieval ground truth**, same rule as P2. Persists
  the user + assistant turns atomically.
- Route `POST /chat/{id}/message` swapped from stub to
  `chat_service.answer_message`.
- Tests: LLM boundary mocked; assert `cited_enrichment_ids` /
  `cited_policy_chunk_ids` match retrieval, LLM-invented citations
  overwritten (parallel to P2's D5 regression test), degrade path
  (embed fails → assistant told "no records retrieved" → answers
  from prior turns only, empty citations).

**Day 5 — Eval-as-a-system**
- `eval_runs` + `eval_results` SQLAlchemy tables. Extend
  `eval/run_eval.py` to write per-run + per-case rows to the DB
  alongside the existing dated JSON report (unchanged).
- New route `GET /eval/history?case_id=&limit=` returns per-case
  historical pass/fail with latency. No new LLM code.
- Tests: real SQLite, no network. Prove that two runs of the same
  case get two rows in `eval_results` and that the aggregate query
  reports "pass rate 1/2" correctly.

**Day 6 — Closeout**
- First-class "Knowledge assistant (P3)" section in `README.md`
  (endpoints, auth header, memory cap, citation contract).
- `NARRATION_LAB.html`: five new day-cards (D2–D6) + a "P3 shipped"
  banner mirroring P2's.
- `NARRATION_STUDY.html`: 15 new interview Qs (3 per day × 5 code
  days) per rule 3-11.
- `ROADMAP.md` DoD boxes ticked; status snapshot flipped to "P3
  DONE, next = P4."
- `AGENTS.md` §4 narration block appended with the six P3 commit
  hashes. Local memory (`narration_track_state.md`) synced.

### Concepts to keep tight

- **Auth first, chat second.** Every /chat route lands with auth
  wired from the start; no "add auth later" TODO. That's how "add
  auth later" turns into "we shipped an unauthed API to prod and
  now have a rollback problem."
- **Existence hiding on 404.** Both "no such session" and "session
  belongs to a different key" return 404 with the same body. An
  attacker who can distinguish them can enumerate valid session ids
  by watching status codes.
- **The LLM chooses the answer. The service chooses the citations.**
  Same rule as P2. If a regression test starts letting the LLM's
  cited_* values through unchanged, the rule has silently broken.

---

## 3C. P4 daily plan — Async doc-processing pipeline

**Goal:** `POST /policies/ingest-async` returns 202 in milliseconds; a
separate Worker process drains a queue and does the chunk-embed-store
work at quota pace. First genuine two-process split on this track.

**Design paper:** [`P4_DESIGN.md`](P4_DESIGN.md) — read it first.
This section is the day plan; that file is the *why*.

### DoD (Definition of Done)

- [x] `P4_DESIGN.md` shipped as Day 1 deliverable *(2026-10-04)*
- [x] `ingest_jobs` table + `JobQueue` abstraction with
      `InMemoryJobQueue` + `POST /policies/ingest-async` (202 +
      job_id, checksum fast-path, backlog 429) + `GET /jobs/{id}` —
      all auth-gated *(Day 2, this commit — 21 new tests: 11 queue
      semantics incl. visibility-timeout redelivery + fresh-receipt,
      10 API incl. dedup x2, 429-leaves-zero-rows, queue-outage-still-202;
      full suite 189 green)*
- [x] Worker: `python -m narration_enrichment.worker` — CAS claim,
      chunk→embed→upsert, DONE/FAILED/DEAD transitions, call-retry
      (tenacity whitelist) vs job-retry (attempts) separation *(Day 3,
      this commit — 13 new tests: happy path via the SHARED
      policy_ingest.ingest, dedup-by-claim x3, transient→FAILED with
      no partial chunks, FAILED reclaim→DONE, budget→DEAD,
      deterministic→DEAD-on-first-attempt x3; full suite 202 green)*
- [x] `SqsJobQueue` behind the same interface, moto-tested + DLQ
      semantics + Terraform for queue+DLQ authored for Rajat (real
      `apply` is his, rule 3-2) *(Day 4, this commit — 7 moto tests
      re-proving the in-memory fake's behavioural claims against the
      real boto3 surface incl. the get_queue() factory end-to-end;
      `infra/main.tf` = queue (900s visibility, 20s long-poll) + DLQ
      (redrive at 5 ≥ app's 3 attempts + 1); full suite 209 green)*
- [x] Recovery sweep (stale QUEUED re-send, stale PROCESSING→FAILED,
      FAILED re-enqueue / DEAD at max) + `GET /ops/ingest`
      (depth/status rollups/oldest-age) *(Day 5, this commit — 8 new
      tests: decision tree leg-by-leg incl. same-sweep re-arm of a
      stale PROCESSING, the zero-sleep full cycle
      (transient→FAILED→sweep→reclaim→DONE), and /ops honest-nulls +
      rollups; full suite 217 green)*
- [x] Closeout: README "Async ingestion (P4)" section, LAB day-cards
      + "P4 shipped (code-side)" Day-6 card, STUDY Qs for every day
      incl. the closeout review (rule 3-11), this DoD ticked,
      AGENTS/FILE_GUIDE synced *(Day 6, this commit)*
- [ ] Live end-to-end against real SQS — **Rajat-driven** session
      once his Terraform apply creates the queue/DLQ. The ONLY open
      box, deliberately not Claude's to tick (rule 3-2); the run
      script incl. the kill-the-worker failure experiment is in
      `infra/README.md`

### Concepts to keep tight

- **Job row = truth, message = hint.** Crash windows are repaired
  from the DB by the sweep, never by trusting the queue.
- **At-least-once + idempotent effects, never "exactly-once".**
  Claim is a CAS on status; the terminal write is already an upsert.
- **Retryable is a whitelist.** Call-level: 429/503/504 only
  (existing rule). Job-level: transient exhaustion retries,
  deterministic errors go DEAD immediately.
- **The queue is the backpressure** — plus an honest 429 at intake
  when the backlog cap is hit, and the existing RateLimiter pacing
  the worker at the true scarce resource (embed quota).

---

## 3D. P5 daily plan — Tool-calling assistant

**Goal:** P3's chat gains four deterministic, read-only, whitelisted
tools over the DB, a bounded loop (max 3 iterations + forced-final),
and the guardrails that make the loop safe: typed args, data-framed
observations, and an earned tool-trail (`tools_used` + a
`tool_invocations` audit table written by the executor, never the
model).

**Design paper:** [`P5_DESIGN.md`](P5_DESIGN.md) — read it first.
The Spring AI port the master plan pairs with P5 is a separate,
Rajat-greenlit unit; this is the Python half.

### DoD (Definition of Done)

- [x] `P5_DESIGN.md` shipped as Day 1 deliverable *(2026-10-04)*
- [x] `tools.py` — Tool dataclass + TOOL_REGISTRY whitelist + the four
      tools (count_transactions / category_breakdown /
      find_transactions / list_policy_docs) with per-tool Pydantic
      args models; pure read-only functions over the Session *(Day 2,
      this commit — 13 tests: per-tool exactness incl.
      substring-must-not-match, the gate's three failure legs
      (unknown/invalid/runtime), catalog-renders-from-registry;
      full suite 230 green)*
- [x] The loop in `chat_service.py` — `_ChatLLMReply` extended into
      the flat step model (action defaults to final_answer, so every
      P3-era test passed UNTOUCHED — the old behaviour is the loop's
      one-iteration case), up to 3 iterations, forced-final with the
      catalog withheld + never-silent fallback, data-framed
      observations; `tool_invocations` table + `ChatReply.tools_used`
      earned from the executor *(Day 3, this commit — 5 new scripted-
      sequence tests, real tools against real rows; full suite 235
      green, 19/19 P3 chat tests unmodified)*
- [x] Guardrail regression pass — unknown tool, invalid args, tool
      exception (`ok=false` row), budget exhaustion, catalog withheld
      on forced-final, audit-matches-tools_used exactly; injection
      framing in the system header *(Day 4, this commit — 9 hostile-
      sequence tests pinning the blast radius: ≤4 calls, nothing
      outside the read-only whitelist executes, no unframed path into
      the prompt, fabricated narratives ship with an empty trail;
      full suite 244 green)*
- [x] Closeout: README "Tool calling (P5)" section, LAB cards +
      banner, STUDY Qs per rule 3-11, this DoD, AGENTS/FILE_GUIDE
      sync *(Day 5, this commit)*
- [ ] Live "does the real model pick good tools" eval — deferred to a
      Rajat-quota-approved run (rule 3-6; mocked sequences cover every
      code-side invariant meanwhile). **The only open box**, alongside
      the master plan's Spring AI port (its own Rajat-greenlit unit)

### Concepts to keep tight

- **Capability is a whitelist.** Registry miss = error observation,
  never execution. Same posture as the retry whitelist and rule 3-10.
- **Read-only is the load-bearing injection defence.** Prompt framing
  is probabilistic; the blast radius is structural.
- **The loop must land.** Budget exhaustion forces a final answer —
  no silent ends, no unbounded wandering.
- **The executor writes the record.** tools_used and tool_invocations
  come from the code path that ran the tool — the model's narrative
  is never the audit.

---

## 3E. P6 daily plan — Agentic workflow (transaction disputes)

**Goal:** an agent loop applied to a genuinely case-varying workflow —
transaction disputes — with the interview-signature "when NOT to agent"
framework, a structural human gate, and **LLM-as-judge eval** (the #1
market-signal deliverable from `JARVIS_CHAIN.md` §2).

**Design paper:** [`P6_DESIGN.md`](P6_DESIGN.md) — read it first.

### DoD (Definition of Done)

- [x] `P6_DESIGN.md` shipped as Day 1 deliverable *(this commit)*
- [x] `disputes` + `agent_steps` tables (UUIDv4 ids, CHECK-constrained
      state machine, named transitions) + CRUD routes (auth-gated,
      existence-hiding), NO agent yet *(Day 2 — 17 tests: 7 state
      machine, 3 CAS/collision/cascade, 7 CRUD; full suite 261)*
- [x] Agent loop: flat step model extended (`tool_call | classify |
      propose | escalate`), checkpoint-then-execute, resumable from
      `step_index`, dual budgets (AGENT_MAX_STEPS=6 per run,
      AGENT_MAX_LLM_CALLS=8 per lifetime, CAS counter), forced-escalate
      on exhaust *(Day 3 — 14 tests incl. safe-default-is-escalate,
      lifetime-budget-refuses-before-provider-spend, resume replays
      observations; full suite 275)*
- [x] Human gate: `/approve` + `/reject` human-only routes (409 unless
      PROPOSED, unreachable from the loop by whitelist construction) +
      adversarial pass (claim-text injection, self-approve attempts,
      budget-exhaust observability) *(Day 4 — 10 tests; the gate proven
      3 independent structural ways: schema Literal, registry noop,
      AST no-call tripwire; full suite 285)*
- [x] LLM-as-judge: `eval/golden_disputes.json` (8 cases incl. a
      REQUIRED injection case) + `JudgeVerdict` rubric (grounded/policy
      0-2 + classification cross-checked by `==` in code, judge's
      opinion surgically overridden + divergence logged) + reuse of
      eval_runs/eval_results + **threshold gate** (fails closed on zero
      verdicts; exits non-zero: grounded<1.5 or class-acc<80%) *(Day 5
      — 12 no-network tests; live runner `run_eval_disputes.py` is
      Rajat's leg per rule 3-6; full suite 297)*
- [x] Closeout: README "Agentic disputes (P6)" section, LAB D2–D6 cards
      + "P6 shipped" banner, STUDY interview Qs (3/day, 15 total),
      ROADMAP DoD ticked, AGENTS §4 + JARVIS_CHAIN §1+§3 synced,
      memory synced *(Day 6, this commit)*

### Concepts to keep tight

- **When NOT to agent is a framework, not a vibe** — three conditions
  (§2 of the design), and P4's ingestion is the deliberate counter-example.
- **The agent proposes; it never disposes.** Approve/reject routes are
  structurally unreachable from the loop (not in the registry).
- **Checkpoint before execute.** A recorded intention with no effect is
  re-runnable; an effect with no record is unauditable.
- **The judge is cross-checked.** Objective fields get `==` in code;
  divergence = judge-reliability finding, not silently trusted.
---

## 3F. Hardening arc (P5.5) — Netflix-class prod failure modes

**Goal:** the synchronous request path gets the survival kit the async
path already has. Catalog + designs: [`PROD_HARDENING.md`](PROD_HARDENING.md)
— read it first; its §1 table is the claims ledger (solved-where /
built-now / honestly-out-of-scope).

### DoD

- [x] `PROD_HARDENING.md` — the 10-class failure catalog mapped to
      this repo + H2–H5 designs + 6 interview Qs *(H1, 2026-10-18)*
- [x] `circuit_breaker.py` — CLOSED/OPEN/HALF_OPEN, whitelist-only
      trips (+ timeouts: gray failure), consecutive-failure threshold,
      injectable clock, lazy transitions, ONE shared breaker for
      enrich + chat (shared upstream = shared fate); OPEN → instant
      503 + Retry-After *(H2, this commit — 12 tests incl. the
      6th-request-never-reaches-the-provider integration proof and
      the chat-gated-by-the-same-breaker proof; full suite 256
      green)*
- [x] Idempotency keys on `/enrich` — Stripe contract: replay on
      (key, same body-hash) with zero LLM spend + replay header, 422
      on key reuse with different body, store 200s only, race resolved
      by unique-constraint re-read returning the WINNER's row *(H3,
      this commit — 6 tests with call-counting mocks incl. the
      replay-skips-limiter+OPEN-breaker+retrieval proof via exploding
      mocks; full suite 262 green)*
- [x] Load shedding — bounded in-flight counter on the sync path,
      overflow → fast 503 + Retry-After:1, batch holds ONE slot,
      finally-released on every path; the full rejection ORDER pinned
      by test rung-by-rung: **replay → shed → quota → breaker**
      (the design sketch said shed→breaker→quota; the code's real
      order keeps the limiter adjacent to the generative call it
      prices, and the H2 wiring comment already owns the one burned
      quota slot while OPEN — the tests pin reality, the paper's Q5
      defends it) *(H4, this commit — 10 tests incl.
      shed-with-exploding-mocks, leak-proof finally, double-release
      guard, replay-served-at-full-capacity; full suite 272 green)*
- [x] Chaos suite + closeout — combined-failure invariants
      (`tests/test_chaos.py`: outage+idempotent-retry-storm absorbed
      at exactly threshold provider calls with nothing garbage-stored;
      open circuit never strands the worker; embed failures never trip
      the generative breaker; chat tools alive with retrieval dead;
      the saturated+open worst-morning recovers in documented order),
      README "Production hardening" section, LAB/STUDY per rule 3-11,
      this DoD, AGENTS/FILE_GUIDE sync *(H5 — 6 tests; 278 green on the arc's pre-P6 base, **331 green**
      after the 2026-10-20 rebase onto P6)*
- [ ] Live chaos drill against real Gemini — **Rajat's** (rules
      3-2/3-6), stays open like P4's SQS leg and P5's live eval

### Concepts to keep tight

- **Four "stop calling" mechanisms, four different signals:** retry
  (this call failed), rate limiter (quota math), breaker (the
  provider is down), shed (we are full). Conflating them is how
  systems end up with one mega-mechanism that does all four badly.
- **Trip on the whitelist only** — a breaker that opens on caller
  bugs turns one weird request into a self-inflicted outage.
- **A fast no beats a slow timeout** — the shed/breaker fast-paths
  answer in microseconds precisely when the system is at its busiest.
- **Only replay 200s** — an idempotency store that replays failures
  defeats the reason clients retry.

---

## 3G. P7 daily plan — Multi-model platform

**Goal:** the platform layer — retrieval that uses both channels
(lexical + dense), LLM calls that are measured (cost/latency rows +
budget alert), and model choice that is data, not code (per-surface
routing + a narrow fallback chain). Unit chosen under the
`JARVIS_CHAIN.md` §2 market-signal weighting (#3 hybrid search, #4
token telemetry).

**Design paper:** [`P7_DESIGN.md`](P7_DESIGN.md) — read it first.

### DoD (Definition of Done)

- [x] `P7_DESIGN.md` shipped as Day 1 deliverable *(2026-10-20)*
- [x] `bm25.py` (Okapi, pure Python, domain-right alnum tokenizer) +
      RRF fusion + `hybrid_*` retrieval in rag.py wired into enrich +
      chat; floors on the dense channel only; `query_embedding=None` ⇒
      lexical-only *(Day 2, this commit — 11 tests incl. the
      embed-outage end-to-end proof (real lexical context in the
      prompt through a dead embed endpoint) and the orphan-row
      resurrection; Citation.similarity_score now carries the FUSED
      score (one P2-era test updated to the new contract); full suite
      342 green)*
- [x] `LlmCall` telemetry rows written non-fatally by the call wrapper
      on all four surfaces (real `usage_metadata` tokens on ENRICH via
      `create_with_completion`; chat joins the dispute surfaces at
      latency/outcome-only this arc — D3 amendment in P7_DESIGN §3:
      chat's mock seam is `_client.create` across ~40 tests, hooks are
      the flagged follow-up) + `/ops/llm` rollup + the
      observe-and-shout daily budget *(Day 3, this commit — 8 tests
      incl. write-failure-never-fails-the-call and the budget shout;
      3 retry tests moved to the new create_with_completion seam,
      intent unchanged; full suite 350 green)*
- [x] `model_router.py` — per-surface model config (`MODEL_ENRICH` /
      `MODEL_CHAT` / `MODEL_DISPUTES`), lazily-cached per-model
      clients with `client_for(default) IS service._client` (the
      identity that kept ~40 mock-seam tests untouched),
      `FALLBACK_MODEL` chain with the narrow trigger (provider-down
      exhaustion only; caller errors never consult it; an OPEN
      circuit never enters the chain; a fallback success heals the
      breaker) *(Day 4, this commit — 10 tests; full suite 360
      green)*
- [x] Closeout: README "Multi-model platform (P7)" section, LAB cards
      + banner, STUDY Qs per rule 3-11, this DoD, AGENTS/FILE_GUIDE/
      CHAIN sync *(Day 5, this commit — full suite 360 green)*
- [ ] **Rajat's legs:** live recall@k eval of hybrid-vs-dense on the
      golden set (rule 3-6), a second real PROVIDER key for the chain,
      P7's AWS half (pgvector/Secrets/API GW/ECS — rule 3-2)

### Concepts to keep tight

- **Ranks fuse; scores don't.** RRF over rank positions — raw
  cosine+BM25 mixing needs calibration that drifts.
- **Measure before you route.** Telemetry rows are the ground the
  router stands on.
- **Fallback answers a different question than the breaker.** Model
  overloaded ⇒ try sibling once; provider down ⇒ fast 503, no costume
  retry storm.
- **Observability never fails the op, and never fakes a number** —
  tokens None when unknown, cost None when tokens None.

---

## 3H. MCP arc — the platform speaks MCP (advanced capability exposure)

**Goal:** expose the platform's tools (P5 registry) + policy corpus (P2)
to any external MCP client (Claude Desktop, Cursor, a customer's agent)
over the Model Context Protocol — with the SAME structural guards the
internal agent has, so an untrusted client's blast radius = a
prompt-injected internal agent's, no more. An advanced-technique arc on
top of P7, chosen on a §3-12 self-walk ("real-time latest techniques,
FDE-differentiating"). **Design paper:** [`MCP_DESIGN.md`](MCP_DESIGN.md).

### DoD

- [x] `MCP_DESIGN.md` — threat model (untrusted transport = inherited
      guards), the 3 primitives' mapping, the hand-rolled-core vs
      `mcp`-SDK-transport honesty, 6 interview Qs *(Day 1, this commit)*
- [x] `mcp_server.py` — `handle_message` JSON-RPC dispatch + initialize +
      tools/list (registry-rendered, drift-proof) + tools/call (via
      `execute_tool`; tool-error `isError:true` vs JSON-RPC protocol
      error never confused); notifications → no reply *(Day 2 — 16 tests
      incl. read-only barrage proving every table unchanged after hostile
      calls; full suite 376; interview-prep GENAI MCP card deposited)*
- [x] resources/list + resources/read over the policy corpus
      (`policy://<doc_id>`), read-only *(Day 3 — initialize now
      advertises resources; barrage extended with a SQL-shaped uri
      (parameterized lookup, clean -32602); +5 tests = 21; full suite
      381; FDE.md S3 deposit)*
- [x] HTTP transport `POST /mcp` + auth (work methods need a key;
      discovery open) + per-key audit log + closeout *(Day 4 — 5 HTTP
      tests; honest call: LLM rate-limiter NOT reused for cheap DB-read
      MCP calls, per-key budget flagged; full suite 386)*. **MCP arc
      (§3H) code-side DONE.**

### Concepts to keep tight

- **MCP is a new transport over an already-hardened boundary, not a new
  boundary.** Same whitelist, typed-args, read-only, auth, cost, framing.
- **tools/list renders from the registry** — the menu and the executor's
  whitelist cannot drift (the `catalog_block()` rule, MCP edition).
- **Tool error ≠ protocol error.** Bad tool name = `isError:true`
  content (model recovers); malformed envelope = JSON-RPC `-326xx`
  (transport-level). Never confuse the two.
- **No write primitive exists** — MCP has no door to ingest/dispute/
  approve/delete. Structural, inherited (the P6 human-gate proof shape).
- **Real transport (`pip install mcp` + FastMCP + stdio/HTTP) is
  Rajat's deployment leg** — the pure protocol core ships + tests here.

---

## 3I. P8 — Capstone: assembly, CI/CD, the delivery story

**Design paper: [`P8_DESIGN.md`](P8_DESIGN.md) (D1 ✅ — §3-14 walk 36, 2026-11-14).**
P8 is NOT a feature arc — the platform exists (468 tests). It is the **delivery
arc**: the gap between "works on the author's machine" and "someone else can pull,
verify, run, deploy."

- [x] **D1** — design paper: gap audit, CI design (2 jobs, zero secrets — the
      walk-29 dividend), the **tests-gate-commits / evals-gate-releases line**
      (deterministic mocked suite on every push; quota'd probabilistic evals on
      deliberate trigger, §3-6), compose-worker + free-surface smoke, the
      [Claude]/[Rajat] table, 6 interview Qs.
- [x] **D2** — ✅ walk 37: `.github/workflows/ci-narration.yml` +
      `ci-ticketing.yml` (two files = the path filter, no third-party action):
      narration = setup-uv + `uv sync --locked` + pytest; ticketing = payment 41
      + notification 5 (Docker-free claim re-proven live before authoring) +
      booking subset 16 + test-compile for the Testcontainers-gated rest,
      honestly labeled; `chmod +x mvnw` (committed from Windows, mode 100644);
      zero secrets; uv + maven caches. Root README badges + "what CI proves"
      block. YAML parse-verified locally; ~~first green RUN needs a push =
      [Rajat]~~ → **Rajat pushed 2026-11-14 → BOTH workflows GREEN on the
      first run (`5a33a25`, verified via the GitHub API 2026-11-15). The
      badges are live; the correctness gate is OPERATING.**
- [x] **D3** — ✅ walk 38: compose **worker** service (same image, shared
      bind-mounted SQLite, `depends_on: service_healthy` so schema creation has
      one owner) + the honest in-memory-queue note (two processes = two queues;
      delivery in compose = the sweep, env-tightened to ~15s+10s; real SQS
      restores hint latency) + **`smoke.sh`** (zero-quota wiring check:
      health/stats/401-posture×3/docs — **live-verified GREEN against a real
      uvicorn**, incl. a live catch: boot requires `GEMINI_API_KEY` from env —
      this machine's `.env` has it commented out).
- [x] **D4** — ✅ walk 40: **`P8_DEPLOY.md`** — the go-live runsheet: every
      accumulated live/cloud leg in ONE ordered checklist (quota-only evals +
      chaos + MCP drill FIRST → SQS leg → the Week-4 stack with a budget guard
      + same-day teardown → P7's AWS half honestly marked DESIGN-ONLY/un-started
      → the not-deploy-shaped parking list), each step pointing at its existing
      detailed doc (zero duplication §3-7), fail-closed eval gates between
      phases. Closing contract: "when every box is ticked, nothing in this repo
      is 'authored but never run'."
- [x] **D5** — ✅ walk 41: closeout — the rehearsable capstone story written
      (`P8_DESIGN.md` §8: "the delivery arc" paragraph + the fallback one-liner),
      every state file flipped, GENAI.md capstone card deposited. **P8 code-side
      DONE → the P1–P8 roadmap is code-side COMPLETE.** What P8 leaves open, by
      design: the runsheet's boxes (`P8_DEPLOY.md`) are [Rajat]'s live legs; a
      `workflow_dispatch` eval stage in CI is named-not-built (needs a secret —
      his call); P7's AWS half remains a decision, not debt.

---

## 4. P4-P8 outline

From `Jarvis_GenAI_Path.md`, not re-derived here — see that file for
strategic reasoning. Compressed status:

- **P4 — Async doc-processing pipeline** ← **AWS ka asli ghar** per the
  master plan. First real microservice split: API service (queue and
  return) + Worker (embedding/LLM heavy). SQS + DLQ + S3 + ECS/Lambda +
  CloudWatch. First application of ticketing-track's outbox learnings
  in Python. **User-owned per §3-2 (AWS work is Rajat's).**
- **P5 — Tool-calling assistant** (Python + Spring AI port). Second of
  the two Spring AI ports (P1 was the first).
- **P6 — Agentic workflow.** Interview line: "when NOT to agent." Loop
  control, guardrails, cost bound.
- **P7 — Multi-model platform.** Routing, fallback, RDS+pgvector,
  Secrets Manager (no more `.env` keys), API Gateway. First multi-service
  split with a gateway.
- **P8 — Capstone.** Full stack, CI/CD, end-to-end system design.

**Rule (from master plan):** P4 is where AWS really lives. Don't sprinkle
random AWS bits into P1-P3 to "get exposure" — each service is learned
by using it in a project that needs it, not by touching it for its own
sake.

---

## 5. Companion files

| File | Category | Purpose |
|---|---|---|
| `README.md` | 📖 Build log | Prose day-by-day story of Weeks 1–4 + engineering decisions. **Read this if you want the story.** |
| `LEARNING_NOTES.md` | 📖 Prose revision | Self-check questions per day, no answers by design. **Revision tool.** |
| `NARRATION_LAB.html` | 🔨 Showcase HTML | Deep concept + build log in mint/teal Narration Lab design system. **Portfolio-shape.** |
| `NARRATION_STUDY.html` | 📘 Personal learning | Rajat's Q&A journal for narration — scaffolded, filled in as teaching-mode sessions happen. **Study tool, distinct from portfolio.** |
| `ROADMAP.md` (this file) | 🗺️ Track roadmap | Where you are, what's next, day-plan for the next project. |
| `P2_DESIGN.md` | 📝 Design + Qs | Design paper for the P2 work unit (RAG over policy docs). |
| `P3_DESIGN.md` | 📝 Design + Qs | Design paper for the P3 work unit (chat / knowledge assistant + auth + eval-as-a-system). |
| `P4_DESIGN.md` | 📝 Design + Qs | Design paper for the P4 work unit (async ingestion: API + Worker split, job table, queue abstraction, idempotency, DLQ, backpressure). |
| `P5_DESIGN.md` … `P7_DESIGN.md`, `PROD_HARDENING.md`, `MCP_DESIGN.md`, `SEMANTIC_CACHE_DESIGN.md` | 📝 Design + Qs | Same contract per later arc — see `FILE_GUIDE.md` for one-liners. |
| `P8_DESIGN.md` | 📝 Design + Qs | P8 capstone D1 (walk 36): the delivery arc — gap audit, zero-secret CI, tests-gate-commits/evals-gate-releases, compose+smoke plan, [Claude]/[Rajat] boundary. |
| `src/narration_enrichment/**.py` | ⚙️ Code | Production source. `main.py`, `service.py`, `models.py`, `db.py`, `rag.py`, `rate_limiter.py`, `correlation.py`, `config.py`, `schemas.py` + the three day-N scratch scripts kept as historical record. |
| `tests/**` | ⚙️ Tests | 168 tests, pytest, no network, no API key (`conftest.py` sets a placeholder). |
| `eval/**` | ⚙️ Eval harness | 12-example golden dataset + `run_eval.py`. Costs real API quota — run manually. |
| `Dockerfile`, `docker-compose.yml`, `pyproject.toml`, `uv.lock` | ⚙️ Config | Local run. |

---

## 6. How to use this file

**Reading it now, mid-project:**
- Section 1 tells you where P1 sits in the P1-P8 arc.
- Section 2 is the compact "what shipped" table — trace any commit
  back to what it covered.
- Sections 3 and 3B are the day-by-day records of P2 and P3 (both
  shipped — their DoD boxes are the audit trail). The next work unit
  is P4; its day plan lands as a new section when Rajat greenlights
  P4 start.
- Section 4 is the far-horizon view.

**Updating this file:**
- When P(N) completes → tick its DoD boxes, flip the status snapshot,
  and write the day plan for P(N+1) as a new section.
- Any user-facing directive I'm given about this track ("prefer X",
  "don't reach for Y") gets captured in the appropriate section or in
  `AGENTS.md` §3, per standing rule §3-9.

**For a fresh session:**
- If the top of section 1 doesn't show which project is 📍 NEXT — this
  file is stale. Fix it before writing any code.

---

*Companion to `Jarvis_GenAI_Path.md` (strategy) and repo-root
`AGENTS.md` §4 (portable state). Update after every finished work unit.*
