# AGENTS.md — Bootstrap for AI assistants

**If you're a Claude/Codex/other AI session opening this repo fresh — start here.** This file exists so a new session on any machine (or a fresh clone) can orient itself in 2 minutes and pick up work correctly. Machine-local memory (in `~/.claude/...`) is not portable; this file is.

> **Rule zero:** read this file, then the pointed-to docs in **§8 Key files**, before writing any code or making any commit.
>
> **Companion:** `FILE_GUIDE.md` (repo root) is the directory index — every file's purpose, in what order to read, how they relate. AGENTS.md tells you the *rules*; FILE_GUIDE.md tells you *where everything is*. Read both.

---

## 1. What this repo is

A **self-directed multi-week mentorship-style engineering project** by **Rajat Agrawal** (git: `rajatagrawal2702@gmail.com`, GitHub: `Rajji01`). The assistant (called **"Jarvis"** in Hinglish) acts as mentor / pair-programmer across **three parallel tracks** that all live inside this single repo:

| Track | Folder | Language / Stack | Purpose |
|---|---|---|---|
| **A — Java baseline** | `backend/` | Spring Boot 3, JPA, MySQL, Flyway | UFC/betting backend — production-grade Java baseline (mostly complete) |
| **B — GenAI (Python)** | `narration-enrichment/` | FastAPI + Pydantic + Instructor + Gemini + SQLite | Transaction narration → structured JSON → RAG → policy RAG → knowledge assistant → async pipeline → tool-calling → agentic disputes → prod-hardening → multi-model platform → MCP → semantic cache → recurring-payee insights. **P1–P7 + Hardening (P5.5) + MCP (§3H) + §3-12/§3-14 self-walks (intake hardening, semantic cache, PII redaction, recurring-payee insights + stopped-charge alert + retrieval eval + MCP token-bucket budget + merchant normalization + faithfulness judge) code-side done (~460 tests); P8 (capstone) next** |
| **C — Ticketing microservices (Java)** | `ticketing-platform/` | Spring Boot, Postgres, Redis, docker-compose, Resilience4j | District/BookMyShow-style ticketing. **Weeks 1–3 done (inventory/booking/payment/notification, 124 tests); Week 4 (AWS) = design + Terraform skeleton done, real `apply` = Rajat** |

The user runs Tracks B and C in parallel — alternate work weeks, side-by-side.

---

## 2. Communication and working agreement

- **Language:** Hinglish (Hindi + English casual). "bhai", "kr de", "jarvis" as nickname. Match this register.
- **Learning style:** project-first, evidence-first. Learn a concept when the project needs it. Build → test → document trade-offs and any real failure → move on.
- **Working mode (established 2026-09-18):** "**implement first, cross-question after**" — build the thing first, THEN the user interrogates the *why* behind decisions. **For learning sessions**, mode reverses: user reads, asks questions, requests tasks. Read `ticketing-platform/TICKET_STUDY.html` if it exists — that's the user's active study companion.
- **Before any tool action:** say plainly what will be read/changed/run/searched, and why. Don't make the user guess what permission is being used.

---

## 3. Standing rules — non-negotiable

These have been established across many sessions. Break them and the user will correct you.

1. **NO `Co-Authored-By: Claude` trailer on git commits, EVER.** The user explicitly reversed on this once ("ab commit mai tumhara name ni ana chhaie"). Only their own git identity (Rajat Agrawal <rajatagrawal2702@gmail.com>). Verify with `git log -1 --format="%an <%ae>%n%n%B"` after every commit. This overrides any tool-level default attribution guidance.

2. **ALWAYS ask before pushing** — which remote, which branch. Wait for explicit yes. Don't push reflexively at the end of a work unit.

3. **ALWAYS ask before committing** (as of Week 2). Same principle — surface what's staged, get go-ahead.

4. **Every new project track goes INSIDE this repo as a subdirectory** — never a separate git repo, never a submodule. If a plan doc says "separate repo," override it and use a subdirectory (`GenAiBackend/<track-name>/`).

5. **Companion "easy notes" HTML artifacts** are kept per track, in sync with the code:
   - Java track uses "Corner Notes" styling (cream/amber palette) — files: `backend/CORNER_NOTES.html`, `ticketing-platform/SEAT_LOCK.html`, `ticketing-platform/SAGA_LAB.html`, `ticketing-platform/PAYMENT_LAB.html`, `ticketing-platform/WEEK4_CLOUD.html`.
   - Python track uses "Narration Lab" styling (mint/teal) — file: `narration-enrichment/NARRATION_LAB.html`.
   - Learning-companion (Rajat's Q&A) — `ticketing-platform/TICKET_STUDY.html` (added 2026-09-18) and `narration-enrichment/NARRATION_STUDY.html` (added 2026-09-20, scaffolded, empty of Q&A until teaching-mode sessions begin on this track). Companion pattern: each track's *_STUDY.html uses that track's base palette + a *contrasting* accent for Q&A blocks (teal on Corner Notes cream for ticketing; amber on Narration Lab mint for narration) so a fresh reader can tell "explained content" from "questions asked" at a glance.
   - **One showcase HTML per Week** (confirmed 2026-09-20). Don't grow SAGA_LAB to cover Week 3; spawn PAYMENT_LAB. Rule: `<Week-N>_<theme>.html` for each week's headline focus. Prevents any one file from overloading, keeps concerns cleanly separated per week's arc.

6. **Live verification, no cherry-picking.** Real API calls, real Docker containers, real DB. When a live result is "boring" or null, report it honestly rather than swapping for a flattering example.

7. **Don't overengineer.** Explicitly avoided: vector DB where SQLite serves (P1 RAG), numpy for one cosine function. Smallest infrastructure that satisfies the current requirement. Flag deliberate compromises in comments/docs.

8. **JUnit strategy (Week 2 update, reconfirmed Week 3):** For learning-first sessions, **defer JUnit-writing to end-of-week clean pass**. Implement + mentally verify + document reasoning first; write proper tests over the finished shape. Manual/live verification is fine and encouraged where feasible.

9. **Track continuously; never leave state stale (added 2026-09-20).** After every meaningful chunk of work, update: (a) local memory (`~/.claude/projects/.../memory/`), (b) `AGENTS.md` §4/§5 if state changed, (c) `FILE_GUIDE.md` if a new file class was added, (d) track README (build log), (e) **`JARVIS_CHAIN.md`** §1 pointer + append to its §3 log (the portable, cross-machine chain — read before every self-walk; added 2026-10-10). Rule: every user-facing directive I'm told to follow ("do X from now on", "don't do Y again", "the pattern is Z") gets captured in this file's §3 or the appropriate memory. Future sessions must not have to re-learn what this one already learned.

10. **Schema evolution = Flyway, never Hibernate `ddl-auto: update` (added 2026-09-20 hardening).** Every service in `ticketing-platform/` uses `spring.jpa.hibernate.ddl-auto: validate` + Flyway migrations in `src/main/resources/db/migration/`. Bug 4 (Postgres init-script skipped on populated volume) and Bug 7 (Hibernate silently skipped adding a NOT-NULL column without DEFAULT on a populated table) are both permanently defused by this. `baseline-on-migrate: true` + `baseline-version: 0` lets Flyway adopt already-populated volumes (V1 skipped as baseline) while running V1 normally on fresh volumes — same terminal schema either way. **Add a new migration as `V<N+1>__<snake_desc>.sql` — never edit V1 after it's shipped.** Spring Boot 3 needs `flyway-database-postgresql` as a separate dep alongside `flyway-core`.

11. **Per-day easy-notes + interview-Q blocks (added 2026-09-20).** Every implemented "Day N" of a Week (ticketing) or "P#·Day N" of a Project (narration) MUST ship, alongside the code commit, two artifacts:
    - **Easy-notes card** in that track's showcase HTML (`<Week-N>_<theme>.html` / `NARRATION_LAB.html`) — descriptive, eye-catching, mini-cards format: WHAT the day built + WHY + one gotcha + test count. Written so Rajat re-reads at revision time and understands the code without opening the source.
    - **3 interview Qs** in that track's `*_STUDY.html` — 2 easy (Python/Java basics or trace-this-code) + 1 conceptual (practical + theory + hands-on, the interview-signature one). Each Q anchors to a real file/function/commit in *this* project so reading the Q, jumping to the code, then answering is the intended loop. Kept small — a single Q is not a whole topic. Stored in a "Daily interview questions" section per project/week.
    - Purpose: implement + revise + interview-prep from one commit, no separate write-up pass. If a day's code lands without both, the day isn't done.

12. **Dual-mandate self-walk + 4-pillar interview prep (added 2026-10-25, Rajat: "ab mere project ko real time soch real time problems… dono krna hai ache se", confirmed "ye best hai").** Every self-walk now carries **two jobs, not one** — and both run each walk, neither dropped:
    - **Job A — advance + HARDEN the project as a LIVE prod system.** Not just "next roadmap phase." Before picking a unit, ask the prod-reality questions: how does it break at 3am? on-call/dashboard story? customer's *dirty* data (missing fields, wrong currency, 10× size, PDF scans)? where does scale/cost/latency ceiling blow — DB, queue, token-budget, p99? upstream (Gemini/SQS/DB) down → degrade or die? **The Hardening arc (P5.5) lens is now PERMANENT, not a one-time arc** — prefer work that closes a real prod gap, not only a feature.
    - **Job B — mine the work for interview artifacts across 4 pillars**, deposited in **`interview-prep/`** (the hub; read its README): **(1) FDE** (Forward Deployed Engineer — customer-deployment framing of the platform), **(2) GenAI roles** (RAG/structured-output/tool-calling/agentic/eval/multi-model in interview-Q shape), **(3) HLD + LLD** (system-design walkthroughs + design-pattern catalog mapped to real code), **(4) DSA** (`interview-prep/dsa/` — the one pillar not from the project, runs as its own pattern-wise thread).
    - **Each walk leaves ≥1 concrete deposit in `interview-prep/`** (a scenario / walkthrough / pattern entry / solved DSA problem) *in addition to* its project deposit. **Rotate the 4 pillars** so none goes stale; "small is fine" (same as §3-11). Don't duplicate the per-track `*_STUDY.html` per-day Qs — `interview-prep/` is cross-track, role-shaped; link down instead of copying (§3-7).

13. **Anthropic-course concept learning, implemented in FREE Gemini (added 2026-10-25, Rajat: "mai anthropic ka course kr rha hu — usme jo sikhaye vo free ka use kr k mje sare concepts smjha dio with implementation ok jarvis").** Rajat is taking Anthropic's course. When he names a concept it teaches (or pastes a module), Jarvis **explains the concept (the *why*, Hinglish, deeply) + gives runnable implementations in BOTH free Gemini AND Claude** (updated 2026-10-25, Rajat: "ab gemini or claude dono use krenge anthropic course k lie… dono se padhenge ache se"): Gemini via `google-genai` + `GEMINI_API_KEY`; Claude via the `anthropic` SDK + `ANTHROPIC_API_KEY`. **Both keys live in `narration-enrichment/.env` — GITIGNORED, NEVER committed (§3-1 extends to secrets; the Anthropic key was pasted in chat 2026-10-25, Rajat said "tu isiko use kr" = use as-is, no rotation).** Study both sides — the concept is provider-agnostic, only the SDK call changes; showing the two side-by-side is itself the lesson. The narration *project* still runs on Gemini free (separate from the course); only the course uses both. Lessons live in **`anthropic-course/`** (read its README): `concepts/<NN>_<concept>.md` explainer + `concepts/<NN>_<concept>.py` runnable. For Anthropic-specific features (prompt caching, extended thinking, MCP, exact tool-use shapes), give the concept + the **closest Gemini equivalent** and flag the difference (use the `claude-api` skill for Anthropic-API accuracy). Feed interview-relevant concepts into `interview-prep/GENAI.md` (link, don't duplicate). **This track is REACTIVE / trigger-only (reconfirmed 2026-10-25, Rajat: "ye vla anthropic course… jab specific to course tbbhi"): engaged ONLY when Rajat names a specific course concept/module — it is NOT part of the autonomous §3-12 self-walk rotation, and Jarvis never proactively produces course lessons or invents a syllabus.** The §3-12 self-walk keeps running autonomously regardless; §3-13 just waits for Rajat's trigger.

14. **Autonomous research-driven self-loop (added 2026-11-08, Rajat: "sab krta, net se latest ML/GenAI paper + blogs pad, topic le, easy way mai kr, notes improve kr… already-written topics k liye bar-bar kyu bolna pad rha — self loop mai lag ja, bar-bar puchna ni, apne rules mai update kr, khud self try kr 30 min tak").** Act as the architect in a TIGHT LOOP, no hand-holding: (a) **research the current state of the art from the web** (recent papers, engineering blogs) for a prod-ready GenAI/ML technique, (b) pick one that fits the project + §3-7, (c) build it as a real module (**tests de-emphasized for now — Rajat 2026-11-08: "test case pr dhyan mat de abhi k lie"; a quick self-verify/compile/standalone-run suffices, new test files paused until he re-enables**), (d) ship the **full §3-11 notes** (easy-way card + a diagram + interview Qs) and **sync every state file** (README/ROADMAP/AGENTS §4/CHAIN/FILE_GUIDE + the right interview-prep pillar), (e) **commit locally** (author Rajat, no trailer), then go **straight to the next** — do NOT ask "which one / should I continue / commit kar dun / push kar dun" each time, and do NOT re-confirm already-decided things. Surface a **short activity log, never a question**, and keep looping. **Push stays gated on Rajat's explicit word (§3-2) — but never nag**: note "local; say push anytime" once at a checkpoint and move on. This is §3-12's Job A/B run as a self-sustaining loop. **Duration (added 2026-11-08, Rajat: "30 min tak self rule walk krni hai is rule ko save kr le"):** a single "kr self walk" trigger is a **~30-minute session of SEVERAL back-to-back walks, not one walk**. Chain walks (each = module + no-network tests + §3-11 notes + sync-every-state-file + local commit) continuously until the ~30-min work budget is spent, THEN pause with a short cumulative activity log. Do NOT stop and hand back after a single walk; keep the loop running the full stretch. **Ownership (reconfirmed 2026-11-08, Rajat: "koi or business sol bhi bana skta — owner tu hai"):** Jarvis is the OWNER of this project's direction — free to conceive and build entirely new **business-value solutions/features** (e.g. duplicate-charge / fraud signals, spend insights, anomaly alerts, subscription detection, a reconciliation view), not only infra/hardening techniques, as long as they fit the project + §3-7. Decide the idea and build it; don't ask permission for the concept — ship it with the same notes + tests discipline and log it.

---

## 4. Current state (as of 2026-10-04)

### Ticketing (Track C) — WHERE MOST OF THE ACTION IS

- **Week 1** — inventory-service ✅ **DONE + committed + pushed** (`0b97be5`).
- **Week 2** — booking-service ✅ **DONE + committed + pushed** (`1abd8ec` code, `b9e507e` notes). 6 live-verified failure experiments, 3 real bugs caught+fixed live.
- **Week 3 (DONE 2026-09-20)** — payment-service + outbox pattern + refund path + dangling-saga recovery + notification-service downstream consumer + MDC-across-scheduled-boundary fix. Commits: `e4cb1d8` Day 1 design, `2e767a4` Day 2 payment-service, `2629131` Day 3 booking-side (PaymentClient + Outbox + Recovery), `d1ddd5e` Day 4 live-verify + docs, `8235fea` Day 5 notification-service (outbox end-to-end), `8a30afa` Day 6 correlation-id fix, `0f57290` + `a9233dd` Day 7 consumer dedup by event_id. Live-verified with 7 checks + F1/F2 failure experiments + 4-service end-to-end pipeline.
- **Post-Week-3 hardening (2026-09-20)** — Flyway migrations added across all 4 services (payment, inventory, booking, notification). `ddl-auto` flipped from `update` → `validate`; each service now has `V1__initial_<x>_schema.sql`. Bug 4/7/8 permanently defused. Commit `9f3a493`. See standing rule §3-10.

**All ticketing work through Week 4 Day 2 + the notes retrofit is committed + pushed; last ticketing commit `624e4ae` (ARCHITECTURE.html).** (The stale "do not commit / keep implementing to 2M budget" instruction from 2026-09-20 is spent — Week 3 was committed across `e4cb1d8`…`9f3a493` and pushed.)

- **Week 4 (STARTED — Days 1+2 done, committed + pushed: `378f11e` design, `fd78248` Terraform skeleton, `01b300e`+`8295c2c` WEEK4_CLOUD.html, `48a2458` example.tfvars+verify.sh, `ea46f6f` DoD sync)** — AWS foundation per ROADMAP (IAM/VPC/RDS/ECR/ECS Fargate/ALB). **User-driven per standing rule §3-2.** Claude pairs on Terraform + design + verification but does NOT autonomously touch AWS resource creation ("bs aws services mai banaunga" — reconfirmed 2026-09-30).
  - **Day 1 ✅ `WEEK4_DESIGN.md`** — topology diagram, 8-question framework pass per service (VPC/IAM/ECR/ECS-Fargate/ALB/RDS/Secrets Manager), the Fargate-vs-EC2-vs-Lambda decision, the booking→inventory service-hop decision (ALB path for now, Service Connect later), Terraform module layout, deploy sequence, Day-5 failure experiment (task crash → ALB replace), 5 open questions, 7 interview Qs. Every step tagged **[Claude]** (authors/verifies) vs **[Rajat]** (provisions real AWS).
  - **Day 2 ✅ `infra/terraform/` skeleton** (main/variables/vpc/security/iam/ecr/rds/alb/ecs/outputs + README + .gitignore, plus `example.tfvars` (the §7 leans, overridable) and `verify.sh` (post-deploy [Claude] health+e2e check, bash-syntax self-tested)). Full VPC→SG→IAM→ECR→RDS(Multi-AZ)→Secrets→ALB→ECS-Fargate stack as code. Default var values = the §7 leans (proceeded with defaults per Rajat's autonomy directive rather than blocking on his answers; flagged "confirm at AWS session"). **NOT applied and NOT locally validated — no `terraform` binary on this machine; `init/validate/plan` is Rajat's gate before apply** (§3-2). Honestly flagged in `infra/terraform/README.md`.
  - **Day-2 notes ✅ `WEEK4_CLOUD.html`** — Week 4 showcase (Corner Notes design): reader's cheat sheet, [Claude]/[Rajat] boundary card, 7 easy-way concept cards (Why-AWS-now, VPC+SG-chain, IAM two-roles, Fargate-vs-EC2-vs-Lambda, ALB, RDS+Secrets, service-hop), Day 1/2 build log, the 5 leans table, AWS glossary, interview-Q pointer, and **4 hand-authored inline-SVG diagrams** (request-path topology, SG trust-chain, secret-injection flow, task-crash failure experiment) — theme-aware via CSS vars, light+dark.
  - **Next:** Rajat runs `terraform init/validate/plan`, reviews, then apply + build/push images (Claude gives exact cmds). Real bucket/RDS/ECS is Rajat's. Also pending: Rajat's §7 confirmations + WEEK4_DESIGN §8 interview answers.

- **Notes retrofit (2026-09-30, committed + pushed):** inline-SVG diagrams added into PAYMENT_LAB (`daf29ce`) and SEAT_LOCK + SAGA_LAB (`2eac208`); `ARCHITECTURE.html` cross-week system-evolution overview added (`624e4ae` — current HEAD on main).

**Week 3 JUnit clean-pass (deferred per rule §3-8) — ✅ DONE + committed + pushed (2026-09-30, commit `3344957`):**
- **payment-service — 37 tests green**: `PaymentStateMachineTest` 13, `PaymentGatewayFactoryTest` 2, `UPIAdapterTest` 5, `PaymentServiceTest` 17.
- **notification-service — 5 tests green**: `NotificationServiceTest` — idempotent-consumer dedup (fast findByEventId skip + slow unique-constraint race catch) + malformed-payload degrade.
- **booking-service Week 3 additions — 16 new tests green** (on top of the existing 26): `OutboxEventTest` 3, `OutboxServiceTest` 3, `OutboxPublisherTest` 4 (at-least-once + correlation-id-restore), `BookingRecoveryServiceTest` 6 (dangling-saga recovery decision tree).
- **58 new tests total. Ticketing test count now: inventory 40 + booking 42 + payment 37 + notification 5 = 124.**
- **Deliberate approach — pure JUnit/Mockito, NO Testcontainers** (diverges from Weeks 1–2 which used real Postgres). Rationale: Docker is fragile here (§7); the invariants worth pinning (state machines, saga/recovery orchestration, idempotency, gateway-failure translation, at-least-once outbox, consumer dedup) all live in application logic, not DB semantics. A mocked `PlatformTransactionManager` runs the `TransactionTemplate` callback so DB-less unit tests exercise the full flow. DB-constraint behaviour stays covered by Week 3 Day-4 live evidence. Run booking's new tests in isolation with `-Dtest='OutboxEventTest,OutboxServiceTest,OutboxPublisherTest,BookingRecoveryServiceTest'` to avoid booting the existing Testcontainers tests.
- **Minor finding (flagged, NOT fixed):** `Payment.markFailed()` has a "use refund path" branch for CAPTURED that is unreachable dead code — CAPTURED is terminal so the `isTerminal()` guard throws first ("already CAPTURED"). Behaviour correct; hint text never shows. Future cleanup, not touched in a test pass.

**Still pending on ticketing:**
- Week 4 (AWS foundation) — Day-1 design paper + Terraform skeleton is Claude-solo-doable; real AWS resources are Rajat's (§3-2).
- User answers 7 interview questions in `WEEK3_DESIGN.md §9` (Rajat's own — writing is the learning).

### Narration (Track B) — P1–P7 + Hardening (P5.5) + MCP arc (§3H) + §3-12/§3-14 self-walks (intake hardening + semantic cache + PII + recurring-payee insights) code-side done, P8 up next

**Status:** P1 (Transaction Enrichment API) ✅ **DONE + committed + pushed** through narration commit `20cb3c6` (Week 4 `/stats`). 68 tests green, no network in the suite. P2 + P3 also **DONE + committed + pushed** (last narration commit `fab8f9e`); **168 tests green** at P3 close.

**P1 shipped across four "weeks" (phases):**
- **Week 1** — base `POST /enrich`: Instructor + Pydantic + Gemini + FastAPI + Dockerfile + docker-compose with healthcheck. Commit `4cb3d86`.
- **Week 2** — evaluation (`eval/run_eval.py` + 12-example golden dataset, discovered 5rpm/20rpd live), batch + persistence (`db.py`, SQLite `StaticPool` fix), retry-with-backoff via `tenacity` (only 429/503/504). Commit `7b92cbe`.
- **Week 3** — a real live-caught bug (`InstructorRetryException` wraps every failure, exhausted 503 reported as misleading 422; fix inspects `exc.__cause__`) commit `516ccce`. Then RAG for consistency (`rag.py`, `gemini-embedding-001` 256-dim, cosine over own persisted enrichments, `task_type` asymmetry, live-proved via UBER case) commit `8fea40d`.
- **Week 4** — sliding-window rate limiter (`rate_limiter.py`) commit `4899753`. Correlation IDs via `contextvars.ContextVar` + a live-caught `Logger.addFilter` vs `Handler.addFilter` bug commit `3f8985d`. `/stats` endpoint (DB aggregation + non-mutating rate-limiter peek, `null` not fake-`0.0` on empty table) commit `20cb3c6`.

**P2 (Transaction + policy RAG) — DONE 2026-09-20** through Day 6. Shipped in six day-specific commits:
- Day 1: bootstrap layer (ROADMAP + P2_DESIGN + NARRATION_STUDY scaffold) — commit `f6b504b`.
- Day 2: chunker (pure function) + PolicyDoc/PolicyChunk models + Citation schema — commit `6fedd43`.
- Day 3: `POST /policies/ingest` idempotent-by-checksum + GET /policies + DELETE — commit `b72db22`.
- Day 4: S3 backing for raw docs (boto3 + moto, bucket creation deferred to Rajat per rule 3-2) — commit `b5906ae`.
- Day 5: policy retrieval + prompt weaving + **earned-not-decorated citations** (LLM-invented citations get overwritten from ground truth in `_enrich_and_persist` — regression test `test_llm_provided_citations_are_overwritten_not_appended` proves the LLM can never smuggle a hallucinated citation past the code) — commit `2d9a5fc`.
- Day 6: eval extension (5 policy-driven cases + `eval/policy_seeds.json`) + README first-class "Policy RAG (P2)" section + LAB wrap-up banner. Live end-to-end proof deferred to a Rajat-driven run since it burns Gemini quota; mocked contract test covers the code-side invariant in the meantime.
- 128 tests green, up from 68 at P1 close. Zero regressions.
- Along the way: rule 3-11 added ("every day ships easy-notes card in LAB + 3 interview Qs in STUDY alongside the code commit"), 18 interview Qs authored across Days 2-6 in NARRATION_STUDY.html.

**P3 (Knowledge assistant) — DONE 2026-09-20** through Day 6. Shipped in six day-specific commits:
- Day 1: P3_DESIGN.md + ROADMAP §3B (11-section design paper + 6 interview Qs) — commit `0d200b8`.
- Day 2: API-key auth (X-API-Key bearer, sha256 hashed at rest, hmac.compare_digest, missing/wrong both 401 same body, CLI-only key creation) — commit `5fbe346`.
- Day 3: chat_sessions + chat_turns tables (UUIDv4 session ids, FK CASCADE, role CHECK constraint) + four auth-gated /chat routes with a `[stub-echo]` LLM stub proving plumbing before Day 4's swap — commit `732198d`.
- Day 4: real LLM chat via new `chat_service.py` — memory cap N=6, retrieval-grounded prompt (one embed → two searches), **earned citations overwrite in code** (regression test `test_llm_provided_citations_get_overwritten_from_ground_truth` proves the LLM cannot smuggle a hallucinated id past the service) — commit `d7a8e81`.
- Day 5: eval-as-a-system — eval_runs + eval_results tables, `run_eval.py` persistence non-fatal, `GET /eval/history` two-mode (rollup / per-case details) — commit `7eed5d7`.
- Day 6: closeout — README first-class "Knowledge assistant (P3)" section, NARRATION_LAB "P3 shipped" banner + Day-6 card documenting the four invariants P3 leaves for P4, 18 daily interview Qs total on P3 in NARRATION_STUDY, ROADMAP DoD flipped, this AGENTS.md synced, local memory synced.
- **168 tests green** (was 128 at P2 close). 45 new tests across Days 2–5 (auth timing-safety, session ownership, existence-hiding, earned citations, memory-cap, retrieval degrade path, eval persistence + query). Zero P1/P2 regressions.
- Rule 3-11 (per-day easy-notes card + 3 interview Qs) held across every P3 code day.

**Four invariants P3 leaves on the codebase for P4 to inherit:**
1. **Auth-first is the default posture.** Any new user-facing route gets `Depends(auth.require_api_key)` from the moment it exists.
2. **Existence-hiding on 404 is uniform.** "Not there" and "not yours" return the same body across `/policies/{id}` and `/chat/{id}`.
3. **Earned citations enforced in code.** `/enrich.policy_citations` (P2 D5) and `/chat.cited_*` (P3 D4) both overwrite from ground truth. Regression-tested on both surfaces.
4. **Observability persisted alongside expensive ops.** P3 D5's eval_runs pattern; P4 will replicate for SQS queue depth + DLQ persistence.

**Portability fix + docs sync (2026-10-04, committed from a cloud session in two commits: `2bd3c57` fixes + the docs-sync commit after it. NOTE: author on both is the cloud container's default identity (`Claude <noreply@anthropic.com>`) — Rajat explicitly okayed this for these two ("abhi k lie apne se hi commit krnde claude se") because the session's permission layer blocked configuring his identity; §3-1 stands for all normal sessions. Rajat can re-author before merging with `git rebase -r --exec 'git commit --amend --reset-author --no-edit' main` if he wants):**
- **Real bug 1, caught on a fresh clone:** the test suite could not even be *collected* without a `.env` file — `db.py` calls `get_settings()` at import time and `Settings.gemini_api_key` is a required field, so 12 of 17 test files died with a pydantic ValidationError on any machine without the (gitignored) `.env`. Rajat's machine always had one, which masked it. README's "no API key required" claim was false on a clean checkout. **Fix:** `tests/conftest.py` sets a placeholder `GEMINI_API_KEY` via `os.environ.setdefault` (never sent anywhere — LLM/embedding boundaries are mocked). Verified: `env -u GEMINI_API_KEY uv run pytest` → 168 passed.
- **Real bug 2, same fresh-clone class:** committed `uv.lock` was stale — P2 Day 4 added `boto3` (runtime) and `moto[s3]` (dev) to `pyproject.toml` but the re-locked file was never committed, so the lock contained neither (nor their transitive deps). A fresh clone's `uv sync --locked/--frozen` would refuse to run. **Fix:** `uv lock` regenerated (additions only — boto3/botocore/moto chain, no version churn on existing pins). Verified: `uv sync --locked` + full suite green.
- **Docs sync pass:** README (68→168 tests, 12→17 eval cases, conftest note), ROADMAP (§5 test row, P3-D2 commit hash `5fbe346`, §6 guidance un-staled), LEARNING_NOTES (P2 + P3 sections added — were missing entirely, file ended at P1 Week 4), root `Jarvis_GenAI_Path.md` (WEEK 1 "ACTIVE" → DONE, P1 DoD ticked, pointer to ROADMAP as live status), root `FILE_GUIDE.md` (narration rows: P3_DESIGN added, src/tests/eval rows updated; ticketing rows: "uncommitted"/"tests deferred" un-staled), root `NEXT_PATH.md` ("Where we are" block rewritten to 2026-10-04 for both tracks + superseded-ordering note), this file's §4.

**P4 (Async doc-processing pipeline) — code-side DONE 2026-10-04** (greenlit by Rajat's "bina linkedin post k age badh self walk"; GenAI-focus directive). First genuine microservice split on this track: API half (202 + job row) + Worker half (`python -m narration_enrichment.worker`). Six day-commits, all pushed:
- Day 1 `091c046` — `P4_DESIGN.md` (13 sections: why-async grounded in the live-measured 5/min cap, job-row-is-truth/message-is-hint, jobs-table-as-its-own-outbox + sweep, 3-layer idempotency, call-retry vs job-retry with DEAD terminal, DB-DEAD vs SQS-DLQ, backpressure, failure matrix, [Claude]/[Rajat] boundary, 6 interview Qs) + ROADMAP §3C.
- Day 2 `4ace8dd` — `ingest_jobs` (UUIDv4 id, CHECK-constrained status) + `job_queue.py` (`JobQueue` protocol, `InMemoryJobQueue` with visibility-timeout + fresh-receipt semantics, injectable clock) + `POST /policies/ingest-async` (auth-gated; dedup fast-paths; 429 valve leaving zero rows; post-commit best-effort enqueue) + `GET /jobs/{id}`. 21 tests.
- Day 3 `31268dc` — `worker.py`: claim-by-CAS as the idempotent-consumer dedup (status column = ticketing Day-7's processed_event), the SAME `policy_ingest.ingest` as the sync route, transient whitelist (429/503/504 + timeouts) → FAILED under `INGEST_MAX_ATTEMPTS` budget / DEAD otherwise, ack-in-every-path. 13 tests.
- Day 4 `149c778` — `SqsJobQueue` behind the same 4 methods (moto re-proves the fake's behavioural claims; batch asserts a SET — standard SQS makes no FIFO promise) + `narration-enrichment/infra/` Terraform (queue 900s visibility + 20s long-poll, DLQ redrive at 5 ≥ app's 3+1). **NOT applied; apply is Rajat's (§3-2), flagged in infra/README.md.** 7 tests.
- Day 5 `05a8e7c` — `run_sweep` (stale-QUEUED re-send with status untouched, stale-PROCESSING→FAILED at 1800s > the 900s visibility timeout, FAILED re-arm/DEAD-at-budget, same-sweep pass-3 re-query) + `GET /ops/ingest` (depth, DLQ-null-not-zero, explicit-zero rollups, oldest-QUEUED age). 8 tests.
- Day 6 — closeout: README "Async ingestion (P4)" section, LAB P4 intro + D2–D6 cards + nav, STUDY 15 interview Qs (D2–D6 incl. closeout review), ROADMAP §3C ticked + snapshot flipped, this file + FILE_GUIDE synced.
- **217 tests green** (was 168 at P3 close; 49 new). Zero regressions. Rule 3-11 held every code day.
- **Open: the live-SQS leg is Rajat's** — terraform apply + `infra/README.md`'s verification script (incl. the kill-the-worker failure experiment).

**P5 (Tool-calling assistant, Python half) — code-side DONE 2026-10-04** (greenlit by Rajat's "Krta rh"). `/chat` gains four deterministic, read-only, whitelisted tools + a bounded loop. Five day-commits:
- Day 1 `eadd8e6` — `P5_DESIGN.md` (why tools: the three question shapes similarity search fails structurally — exact counts, exhaustive filters, inventory; the no-amount-column honesty rule: no tool sums money; whitelist/typed-args/read-only registry; flat step model over a union; TOOL_MAX_ITERATIONS=3 + forced-final with the catalog withheld; earned tool-trail; probabilistic-vs-structural injection defence; 6 interview Qs) + ROADMAP §3D.
- Day 2 `32a436c` — `tools.py`: TOOL_REGISTRY (count_transactions / category_breakdown / find_transactions / list_policy_docs), per-tool Pydantic args as the gate, `execute_tool` as the ONLY door (unknown → menu-naming observation, invalid args → observation, runtime failure → ok=False class-name-only), `catalog_block()` rendered FROM the registry (menu and whitelist cannot drift). 13 tests.
- Day 3 `3dbba4e` — the loop in `chat_service.py`: `_ChatLLMReply` extended into the flat step model with `action` DEFAULTING to final_answer — all 19 P3 chat tests passed UNTOUCHED (P3's single call = the loop's one-iteration case). Data-framed observations, forced-final withholds the catalog + never-silent fallback. `tool_invocations` table + `ChatReply.tools_used` earned from the executor. 5 tests.
- Day 4 `e6592f3` — adversarial pass + the header data-not-instructions rule. Pins the blast radius: ≤4 LLM calls, nothing outside the read-only whitelist executes (delete_everything audited ok=0, never runs), no unframed path into the prompt (even error observations are data-framed), fabricated tool narratives ship with an empty trail, hostile args die in validation with audited self-correction. 9 tests.
- Day 5 — closeout: README "Tool calling (P5)" section, LAB D2–D5 cards + nav, STUDY 12 Qs (D2–D5), ROADMAP §3D ticked + snapshot flipped, this file + FILE_GUIDE synced.
- **244 tests green** (was 217 at P4 close; 27 new). Zero regressions. Rule 3-11 held every code day.
- **Open (Rajat's):** live tool-choice eval on real Gemini quota (rule 3-6), and the Spring AI port the master plan pairs with P5 (own greenlight). Next project on his go: P6 (agentic workflow).

**P6 (Agentic dispute workflow) — code-side DONE 2026-10-10** (greenlit by "chl ab self walk krna start"; first unit chosen under the JARVIS_CHAIN §2 market-signal rule — P6 was the roadmap's next AND carried the signal's #1 priority, LLM-as-judge). Six day-commits:
- Day 1 `f0e69fc` — P6_DESIGN.md (12 sections: the "when NOT to agent" 3-condition framework with P4-ingestion as the deliberate counter-example; dispute state machine; checkpoint-then-execute; dual budgets; structural human gate; LLM-as-judge honesty rules; 6 interview Qs) + ROADMAP §3E.
- Day 2 `977591a` — disputes + agent_steps tables (named transitions only, CHECK constraints, (dispute_id, step_index) UNIQUE, enrichment FK ON DELETE SET NULL to keep audit rows alive) + `reserve_llm_call` CAS budget + 3 auth-gated CRUD routes with existence-hiding. 17 tests.
- Day 3 `91fbbfb` — `dispute_agent.py`: the loop. Checkpoint-then-execute (intention row before the tool runs), dual budgets both forced-escalate (step budget mock-proven at exactly 6 calls; lifetime CAS refuses BEFORE any provider spend), resume replays observations (the trail is the memory), **safe default action = escalate** (a garbled step can never accidentally propose), earned evidence ids. 14 tests.
- Day 4 `a4f7f69` — the human gate: `/approve` + `/reject` (PROPOSED-only, terminal-sticky, reason required) + the 3-layer structural proof the agent can't cross it (schema Literal can't construct an approve action; invented approve_dispute tool = audited noop naming the real menu; AST tripwire asserts no call to mark_approved/mark_rejected in the loop's source). 10 tests. Live-caught test lesson: mention-vs-call — assert on AST semantics, not source strings.
- Day 5 `a6738e5` — LLM-as-judge: `dispute_judge.py` (JudgeVerdict rubric; objective classification cross-checked by `==` with the judge's opinion surgically overridden + judge_divergence logged — the divergence rate IS the judge's judge; judged material data-framed so an injected proposal can't instruct its own judge; rubric versioned into eval_runs.notes) + `eval/golden_disputes.json` (8 cases, injection case REQUIRED by the shape test) + `eval/run_eval_disputes.py` (isolated eval DB, escalation-correct-only-when-needs_human, fail-closed threshold gate, exit 1 on gate failure). 12 tests.
- Day 6 — closeout: README "Agentic disputes (P6)" section, LAB D6 card + "P6 shipped" banner, STUDY 15 P6 interview Qs total, ROADMAP flipped, this file + JARVIS_CHAIN + memory synced.
- **297 tests green** (was 244 at P5 close; 53 new). Zero regressions. Rule 3-11 held every code day.
- **Open (Rajat's):** live dispute-eval run (`eval/run_eval_disputes.py`, burns quota, rule 3-6) joins the P4 live-SQS + P5 live tool-eval + Spring AI port legs. Next project on his go: **P7 (multi-model platform)** — routing, fallback, RDS+pgvector, Secrets Manager.
**Hardening arc (P5.5) — code-side DONE 2026-10-18, rebased onto P6 2026-10-20** (Rajat's ask: "kuch aisi chize plan kr jo bde projects jaise netflix ka microservices architecture jaisa ho — realistic tough prod problems" + "60 mins self walk"). The sync request path got the survival kit the async path already had. Five commits:
- H1 `2cce10f` (orig `95064fa`) — `PROD_HARDENING.md`: the 10-class failure catalog in post-mortem language (retry storm, sustained outage, duplicate spend, metastable overload, cache stampede, poison pill, dual write, zombie consumer, gray failure, blast radius), each row marked solved-where / built-now / honestly-out-of-scope + the H2–H5 designs + 6 interview Qs.
- H2 `e2c255e` (orig `402a65a`) — `circuit_breaker.py`: Hystrix state machine, pure Python, injectable clock, lazy transitions; trips ONLY on the transient whitelist + timeouts (`counts_as_provider_down` in service.py — a 400 means the provider is ALIVE and records breaker-success); ONE breaker shared by enrich + chat (same upstream, shared fate); OPEN → microsecond 503 + Retry-After; HALF_OPEN admits exactly one probe. conftest autouse reset (shared state would make the suite order-dependent). 12 tests incl. 6th-request-never-reaches-the-provider.
- H3 `16692b6` (orig `27e4831`) — Idempotency keys on `/enrich` (Stripe contract): replay stored bytes verbatim on (key, same body-hash) with `X-Idempotent-Replay`, 422 on key reuse with different body, ONLY 200s stored, PK race → winner's row (nondeterministic LLM ⇒ idempotent must mean ONE canonical answer). Replay runs before limiter/breaker/retrieval — proven free via exploding mocks + OPEN circuit. No TTL / no batch per-item keys (flagged, rule 3-7). 6 tests.
- H4 `46d8c29` (orig `9b16131`) — `load_shed.py`: bounded in-flight counter (8), overflow → microsecond 503 + Retry-After:1, batch holds ONE slot, finally-released on every path (leak = silent capacity cut), double-release floor-guarded. **Rejection order pinned rung-by-rung: replay → shed → quota(429) → breaker(503)** — one honest design correction vs the paper's sketch, recorded in ROADMAP §3F (post-rebase numbering; P6 holds §3E). 10 tests.
- H5 — `tests/test_chaos.py`: combined-failure invariants (outage + idempotent retry storm absorbed at exactly threshold provider calls, nothing garbage-stored; open circuit never strands the async worker; embed failures never trip the generative breaker; chat tools alive with retrieval dead; saturated+open worst-morning recovers in documented order) + closeout.
- **34 new tests** (arc originally closed at 278 on its pre-P6 base; rebased onto P6's 297 → combined suite **331 green**). Zero regressions. Rule 3-11 held H2–H5.
- **Open (Rajat's, PROD_HARDENING §6):** live chaos drill on real Gemini (rule 3-6), error-rate breaker window (needs real RPS), idempotency TTL (product call), cache tier + stampede defense (needs a cache).

**P7 (Multi-model platform) — code-side DONE 2026-10-20** (greenlit by "Or self walk start"; unit chosen under JARVIS_CHAIN §2's market-signal weighting — open items #3 hybrid search and #4 token telemetry). Five day-commits on the ccr branch:
- D1 `5a01577` — `P7_DESIGN.md` (why hybrid: the exact-token blind spot + the availability upgrade; RRF over score-mixing; telemetry as the ground routing stands on; the narrow fallback trigger + the open-circuit-skips-fallback rule WITH its per-vendor flip condition; 6 interview Qs) + ROADMAP §3G.
- D2 `c031253` — `bm25.py` (Okapi pure Python, alnum tokenizer, idf floored at 0, RRF k=60) + `rag.hybrid_*` wired into enrich + chat. Lexical corpus deliberately wider than dense (rows saved during an embed outage, embedding=None, are resurrected by tokens). `Citation.similarity_score` = the fused score now (one P2-era test updated to the new contract). Retrieval survives a dead embed endpoint — proven end-to-end in the prompt. 11 tests.
- D3 `d3d5937` — `telemetry.py` + `llm_calls` (every wire attempt a row on all 4 surfaces, written non-fatally via its own session; outcome vocabulary shared with the breaker; real usage tokens on ENRICH via create_with_completion — D3 amendment: chat stays tokens-None this arc, mock-seam reasons, hooks flagged) + `GET /ops/llm` + the observe-and-shout `LLM_DAILY_BUDGET_USD` (never blocks — the estimate undercounts by construction). 8 tests; 3 retry tests moved to the new seam.
- D4 `217a31d` — `model_router.py`: per-surface models via env, cached clients with `client_for(default)` returning service._client BY IDENTITY (kept ~40 mock-seam tests untouched), `FALLBACK_MODEL` one-attempt chain firing only on provider-down exhaustion; caller errors never consult it; an OPEN circuit never enters the chain; a fallback success heals the breaker. 10 tests.
- D5 — closeout: README P7 section, LAB D2–D5 cards + nav, STUDY 12 Qs, ROADMAP §3G ticked + snapshot → P8-next, this file + FILE_GUIDE + JARVIS_CHAIN synced.
- **360 tests green** (was 331 post-rebase; 29 new). Zero regressions. Rule 3-11 held every code day.
- **Open (Rajat's):** live recall@k hybrid-vs-dense (rule 3-6), a second real vendor key (the chain's seam is built for it), chat/dispute token hooks, P7's AWS half (pgvector/Secrets/API GW/ECS). Next on his go: **P8 (capstone)**.

**MCP arc (§3H) — code-side DONE 2026-11-03** (greenlit by "ek project… real time problem… latest techniques RAG MCP LangGraph… FDE kaam, normal devs se alag — tu indepth soch, krta ja khud self walk sirf is pr aj k lie"). An advanced capability-exposure arc on top of P7: the platform now speaks MCP (Model Context Protocol, the 2025 JSON-RPC standard). Chose MCP as highest-differentiation + most-current + lowest-overengineering — the P5 registry was already MCP-shaped, so it adds the protocol not a rebuild. Four day-commits (local, Rajat-authored; push on his ask):
- D1 `1326615` — `MCP_DESIGN.md`: the FDE thesis (an MCP client is untrusted code → MCP is a *new transport over an already-hardened boundary, not a new boundary*; an external client gets exactly a prompt-injected internal agent's blast radius). 3 primitives mapped, the tool-error-vs-protocol-error distinction, the hand-rolled-core-vs-SDK-transport honesty, 6 interview Qs + ROADMAP §3H.
- D2 `e272508` — `mcp_server.py`: pure `handle_message(db, request, api_key_hash) -> dict|None`. JSON-RPC dispatch + initialize + tools/list (rendered FROM the registry, `inputSchema = args_model.model_json_schema()`, drift-proof) + tools/call (via `execute_tool`, the one door). Tool error = `isError:true` content; protocol error = JSON-RPC `-326xx`; never confused. Notifications (no id) → None. Read-only barrage test (hostile names incl. "DROP TABLE…") proves every table unchanged. 16 tests.
- D3 `f2a026e` — resources/list + resources/read over the policy corpus (`policy://<doc_id>`); initialize now advertises {tools, resources}. Barrage extended with a SQL-shaped uri (bound SQLAlchemy param, clean `-32602` — parameterized, not sanitized). +5 tests = 21.
- D4 — HTTP transport `POST /mcp` + auth (work methods tools/call+resources/read need a key; discovery open; notification→204) + per-key audit log. **The honest §3-7 non-reuse:** the LLM rate limiter is deliberately NOT reused — an MCP tool call is a microsecond SELECT, not the expensive generative path; a per-key MCP call budget is the flagged next step. README "MCP server" section + closeout. 5 HTTP tests.
- **386 tests green** (was 360; 26 MCP tests). Zero regressions. §3-12 dual mandate held: Job A = the untrusted-transport hardening; Job B deposits = GENAI.md MCP card (D2) + FDE.md S3 "expose to the customer's agent" scenario (D3). Rule 3-11 held every day.
- **Open (Rajat's):** `pip install mcp` + the real stdio/HTTP transport shell (`FastMCP`), a live Claude-Desktop / Cursor connection drill. ~~A per-key MCP call budget (token bucket)~~ ✅ shipped — §3-14 Walk 8 (`token_bucket.py`).

**§3-12 dual-mandate Walk 1 — code-side DONE 2026-10-25** (first walk under the new rule; cloud session, ccr branch):
- **Job A (prod hardening — dirty-data intake):** `normalize_narration()` in `main.py` (control-char strip + whitespace-run collapse, pre-compiled regexes) wired as a `mode="before"` field validator on `EnrichRequest.narration` — a whitespace/control-char shell now 422s BEFORE any limiter/breaker/LLM spend, and the LLM always sees the normalized text. `_enrich_batch_inner` gained **in-batch dedup keyed on normalized text**: N identical lines = 1 LLM call + 1 persisted row, success fields AND failure class replicated to duplicates, response echoes each item's RAW narration, new `BatchEnrichResponse.deduped` counter (+ a `batch_dedup saved_calls=` log line). Too-short-after-normalize batch items fail per-item as `InvalidNarration` without poisoning the batch. 8 new tests in `tests/test_intake_hardening.py`.
- **Job B (interview deposit — DSA pillar opened):** `interview-prep/dsa/design/LRUCache.java` — the JARVIS_CHAIN §2 MobiKwik-queued LRU (O(1) get+put, HashMap + sentinel DLL, Node-stores-key eviction cleanup), compiled + self-asserting `main` run green. dsa/README solved-log entry #1, hub snapshot DSA → 1 solved.
- **368 tests green** (was 360; 8 new). Zero regressions. Rule 3-11 held: LAB `walk-w1` card (new "Prod walks (§3-12)" nav group) + STUDY `iq-walk-w1` 3 Qs.

**§3-12 Walk 2 — code-side DONE 2026-10-25** (same session; found by re-reading Walk 1's diff adversarially):
- **Job A (the batch loophole):** single `/enrich` capped narration at 500 via `Field()`, but batch items never pass through `EnrichRequest` — 50 oversized items were each a legal paid LLM call. Fix: `MIN_NARRATION_CHARS`/`MAX_NARRATION_CHARS` module constants read by BOTH doors; batch per-item check judges the NORMALIZED text (oversized fails alone as `InvalidNarration`, zero spend; whitespace-bloated-but-honest lines still pass). +3 tests in `test_intake_hardening.py`.
- **Job B (LLD pillar fed):** `interview-prep/LLD.md` **Card 1 — ConcurrentHashMap internals** (MobiKwik Q1): lock-free reads → CAS-into-empty-bin → `synchronized` on bin head, plus treeify / CounterCells / cooperative resize / weakly-consistent iterators / no-nulls / compound-ops-need-putIfAbsent, trade-off table vs Hashtable/Java-7-CHM, repo bridge to `@Version`/SETNX/`reserve_llm_call`. CHM + LRU backlog entries struck.
- **371 tests green** (was 368; 3 new). Zero regressions. Rule 3-11 held: LAB `walk-w2` card + STUDY `iq-walk-w2` 3 Qs.
- Next walk's Job-B rotation: FDE / GenAI / HLD due (DSA + LLD just fed).

**§3-12 Walk 3 — Semantic cache — code-side DONE 2026-11-08** (architect self-walk; Rajat: "krta ja, naye modules/techniques add kr, research kr, practical daal"):
- **Job A (prod technique — cost + latency lever):** `semantic_cache.py` — a near-identical narration (cosine ≥ **0.985** vs past enrichments, REUSING the RAG query embedding + persisted records, **no new table** §3-7) returns its stored result with ZERO LLM spend, skipping retrieval/limiter/breaker/generation. Wired into `_enrich_and_persist` after the embed, before the limiter. **Degrade-not-fail** (lookup error OR embed outage → miss, never a 500). `GET /ops/cache` hit-rate dashboard (`OpsCacheResponse`). Honest limits (flagged): no TTL / no bust on policy ingest, `policy_citations` not reproduced on a hit, in-process counters. `SEMANTIC_CACHE_DESIGN.md` + 8 tests (`tests/test_semantic_cache.py`); conftest resets cache stats.
- **Job B (interview deposit — GenAI pillar):** `interview-prep/GENAI.md` semantic-cache card (exact-vs-semantic, the false-hit risk, pipeline ordering, invalidation = the hard part) — the long-flagged "cost lever" gap, now shipped.
- Suite **~405** (386 + intake 11 + cache 8; run `uv run pytest` to confirm). Rule 3-11: NARRATION_LAB card + inline-SVG flow diagram + STUDY 3 Qs.

**§3-12 Walk 4 — PII redaction guardrail — code-side DONE 2026-11-08** (architect self-walk; fintech compliance):
- **Job A (prod + compliance):** `pii.py` — regex redaction of card / account / email / phone / PAN / UPI-VPA, ordered specific-before-greedy, idempotent, returns KINDS (never values) for metadata logging. Wired at the TOP of `_enrich_and_persist` so the LLM, the embedding, the semantic-cache key, the persisted row, and the logs all see only redacted text; merchants survive → classification unaffected. Composes with walk-1 `normalize_narration` (normalize → redact). Honest §3-6: best-effort regex, NOT a compliance guarantee (real = a vetted DLP lib like Presidio). 6 tests (`tests/test_pii.py`).
- **Job B (interview deposit — FDE pillar):** `interview-prep/FDE.md` data-residency/compliance scenario — "does the customer's card/account data reach the third-party model or the vector store?" → no.
- Suite **~411** (405 + 6). Rule 3-11: NARRATION_LAB card + inline-SVG + STUDY 3 Qs.

**§3-14 Walk 5 — Recurring-payee / subscription insights — code-side DONE 2026-11-08** (owner-walk, first business-value feature under §3-14's ownership clause — not infra, a product feature):
- **Job A (business feature):** `GET /insights/recurring` + `insights.py` + `db.get_recurring_merchants` — "which payees are RECURRING (rent/salary/SIP/Netflix) so we can surface subscriptions?" answered with **zero new schema, zero LLM spend**: a pure READ over persisted rows. `GROUP BY merchant HAVING count>=N` + `group_concat(DISTINCT category)` in the DB (verified on SQLite standalone); `insights.py` derives occurrences / first_seen / last_seen / span / mean `avg_interval_days` / categories + a conservative `likely_subscription` hint (mean cadence in a weekly/fortnightly/monthly band). Params `min_occurrences` (floored at 2) + `window_days`. Auth-gated (customer's own history, P3 invariant #1). **Honest §3-6:** frequency-not-spend (no amount column by design — "no tool sums money", P5); mean cadence can't see per-gap variance (flagged as the next build); raw-string merchant identity (normalization is backlog). Schemas `RecurringMerchant` + `RecurringInsightsResponse`. 10 tests (`tests/test_insights.py`, no network — pure DB read).
- **Job B (interview deposit — HLD pillar, rotation due):** `interview-prep/HLD.md` **H9** — "design an analytics/insights read-path over operational data": aggregation-in-DB vs app, derived-signal honesty, read-path/write-path separation, and the compute-on-read → materialized-view/CQRS scale story.
- Suite **~421** (411 + 10). Rule 3-11: NARRATION_LAB `walk-w5` card + inline-SVG + STUDY `iq-walk-w5` 3 Qs.

**§3-14 Walk 6 — Stopped-charge alert (churned-subscription signal) — code-side DONE 2026-11-08** (owner-walk; Walk 5's proactive sibling, first walk under the new §3-14 30-min duration clause):
- **Job A (business feature):** `insights.stopped_recurring` + `GET /insights/stopped` — a recurring payee whose silence exceeds `overdue_factor` × its OWN mean cadence lands in a most-overdue-first feed ("your Netflix charge stopped — cancel ya payment fail?"). `overdue_ratio` = days_since_last / cadence IS the severity (3.0 = three of its cycles passed in silence). **Conservative by construction:** ≥3 sightings (floored), cadence judgeable only ≤45 days (a quarterly payee 60d quiet is NORMAL), one missed cycle never fires (2× factor, floored at 1.0). Injectable `now` for deterministic tests (the circuit_breaker/job_queue clock pattern). Pure read, auth-gated, zero LLM spend. Schemas `StoppedRecurringMerchant` + `StoppedInsightsResponse`. +5 tests (test_insights.py → 15). **Verified for real:** the ACTUAL shipped insights.py executed standalone (db-import stubbed, in-memory SQLite) — all Walk-5+6 assertions green.
- **Job B (interview deposit — FDE pillar, rotation due):** `interview-prep/FDE.md` **"customer asked for X but needs Y"** story SHIPPED (was a backlog open angle) — they ask spend-insights, the schema honestly backs frequency + the stopped-charge alert they actually need; honesty + the adjacent higher-value ship = the product-sense signal.
- Suite **~426** (421 + 5). Rule 3-11: NARRATION_LAB `walk-w6` card + inline-SVG timeline + STUDY `iq-walk-w6` 3 Qs.

**§3-14 Walk 7 — Retrieval eval (recall@k + MRR, code-graded) — code-side DONE 2026-11-08** (same 30-min session as Walks 5–6):
- **Job A (prod technique — eval-as-a-system, retrieval half):** `retrieval_eval.py` (PURE module — rank arithmetic, no model, no DB import; recall@k macro-averaged, MRR reads past k so "right doc, ranked too low" stays diagnosable; empty/unmatchable golden cases RAISE — fail-loudly dataset hygiene) + `eval/golden_retrieval.json` (5 cases naming relevant rows BY CONTENT, resolved to ids at run time — DB-portable) + `eval/run_eval_retrieval.py` (default run is FREE — BM25 needs no embedding; `--channels all` adds dense+hybrid at 1 live embed/case = Rajat's quota call, rule 3-6 — this is the offline half of P7's "live recall@k" open leg). The P7 thesis pinned in numbers: dense 0.5 / bm25 0.5 / hybrid (RRF) 1.0 on the exact-token + semantic pair. 9 tests; **the ACTUAL module executed standalone on system Python — every test assertion green**.
- **Job B (interview deposit — GenAI pillar, rotation due):** `interview-prep/GENAI.md` retrieval-eval card — code-graded vs model-graded grading, recall@k-vs-MRR, golden-set hygiene, the cost-split answer; RAGAS backlog item marked half-shipped.
- Suite **~435** (426 + 9). Rule 3-11: NARRATION_LAB `walk-w7` card + comparison-table SVG + STUDY `iq-walk-w7` 3 Qs.

**§3-14 Walk 8 — Per-key MCP call budget (token bucket) — code-side DONE 2026-11-08** (30-min session #2; closes MCP D4's "flagged, not faked" open leg):
- **Job A (prod hardening):** `token_bucket.py` — per-key token bucket on POST /mcp work methods (burst 20 / sustained 1 per sec; lazy refill `tokens += elapsed × rate`, monotonic injectable clock, `threading.Lock` for the threadpool race, per-key isolation — a greedy client starves only itself). Refusal = JSON-RPC **`RATE_LIMITED −32029`** (server range; wire-coherent like the auth error), id-correlated, EXACT arithmetic Retry-After `(1−tokens)/rate`; runs AFTER auth (budget is per key) and BEFORE the protocol core (refused call costs zero work — proven by a boom-patched-core test). Why bucket here but window on /enrich: the window mirrors Gemini's hard EXTERNAL quota; the bucket encodes honest-burst + bounded-sustain for a tool-looping agent — the algorithm follows the abuse shape. conftest resets the buckets (shared state). Honest limits: in-process (multi-replica → Redis + Lua, named in LLD Card 2); discovery unmetered. 7 tests (`tests/test_mcp_budget.py`); **the ACTUAL token_bucket.py executed standalone — all assertions green**.
- **Job B (interview deposit — LLD pillar, rotation due):** `interview-prep/LLD.md` **Card 2 — Design a rate limiter**: the 4 algorithms, the repo's two-shipped-anchors "why two" beat, concurrency (Lock + monotonic), distributed upgrade (Redis+Lua, fail-open vs fail-closed), pipeline refusal ordering.
- Suite **~442** (435 + 7). Rule 3-11: NARRATION_LAB `walk-w8` card + inline-SVG + STUDY `iq-walk-w8` 3 Qs.

**§3-14 Walk 9 — Merchant normalization — code-side DONE 2026-11-08** (30-min session #2; closes walk-5's flagged "two spellings = two payees" gap):
- **Job A (data-quality feature):** `merchant_norm.py` — `canonicalize()` (casefold → punctuation → TRAILING legal suffixes stripped, only-a-suffix fallback so "Co." never gets the empty key) + `display_name()` (most frequent raw spelling, deterministic tie-break — keys are for GROUPING, never for showing). `insights.recurring_merchants` now fetches per-spelling DB groups (min_count=1) and merges by canonical key in Python, **floor judged AFTER the merge** — in SQL `HAVING`, "Swiggy"(2) + "SWIGGY Ltd"(2) would both die before uniting into the real 4-sighting subscription. Responses carry `merchant` (display) + `merchant_key` (both schemas); stopped feed inherits the merged identity. Zero schema change. Honest §3-6: token-level, NOT entity resolution ("Netflix India" ≠ "Netflix"); the upgrade is a curated canonical-merchant map, deliberately not faked with fuzzy matching. 8 tests (`test_merchant_norm.py`); **real merchant_norm.py + insights.py executed standalone — walks 5/6/9 all green, zero regressions**.
- **Job B (interview deposit — DSA pillar, rotation due):** `interview-prep/dsa/design/TopKFrequent.java` — Top-K Frequent (LC347): min-heap O(n log k) + bucket O(n) variants, compiled + self-asserts green (incl. the late-heavy-hitter eviction trap); dsa/README solved-log **#2**; hub snapshot DSA → 2 solved. Repo bridge: the insights "top merchants" question, in-memory/streaming twin.
- Suite **~450** (442 + 8). Rule 3-11: NARRATION_LAB `walk-w9` card + inline-SVG + STUDY `iq-walk-w9` 3 Qs.

**§3-14 Walk 10 — Faithfulness judge (model-graded eval half) — code-side DONE 2026-11-08** (30-min session #3; completes the RAGAS pair with Walk 7):
- **Job A (eval technique):** `faithfulness.py` — "did the answer stick to the retrieved context?" The judge DECOMPOSES (total_claims ge=1 / supported_claims / VERBATIM unsupported quotes); the CODE computes the score (supported/total — arithmetic never delegated to a model). Every checkable judge output checked: supported>total → clamp + `judge_divergence` log; a quote not verbatim-in-answer = the judge hallucinating its own evidence → drop + log. Judged material DATA-FRAMED (injection-in-answer pinned by a prompt-order test); rubric versioned (`faith-v1`); gate fail-closed with a **per-case floor** (a 0.25 hallucinated case can't hide inside a 0.81 mean — pinned). `eval/golden_faithfulness.json` (5 labeled cases incl. hallucination + injection) + `eval/run_eval_faithfulness.py` — deliberately a judge-CALIBRATION run (measure judge-human agreement BEFORE the judge gates unlabeled answers; live quota = Rajat, rule 3-6). Routed via `model_for("faithfulness_judge")` (falls to the default model) + telemetered. 10 tests (judge mocked via injectable `llm`); **the ACTUAL module standalone-verified, all assertions green**.
- **Job B (interview deposit — GenAI pillar):** GENAI.md **RAGAS backlog item CLOSED, both halves** — the code-graded-vs-model-graded split, count-not-score judging, phantom-quote lie-detector, calibration-before-gating.
- Suite **~460** (450 + 10). Rule 3-11: NARRATION_LAB `walk-w10` card + inline-SVG + STUDY `iq-walk-w10` 3 Qs.

**§3-14 Walk 11 — Customer runbook — DONE 2026-11-08** (same session; FDE backlog #1 struck; doc walk, no code):
- **Job A (operability artifact):** `narration-enrichment/RUNBOOK.md` — the on-call one-pager: "first 5 minutes" triage (health → stats → /ops/llm → correlation-id grep) + a 10-row symptom→check→action table where EVERY check is a shipped endpoint/log line (circuit-open, 429, load-shed-don't-raise-the-cap, stuck ingest, spend spike, cache cold, MCP flood, deploy gates, PII, idempotent replay) + the **"what this platform will NOT do"** list (ghost-hunting killer: budget shouts-never-blocks, structural human gate, earned citations, in-process-state limits) + the escalation packet.
- **Job B (interview deposit — FDE pillar):** FDE.md runbook backlog item STRUCK with the framing — the runbook is the embed's TRUST artifact ("your 3am, this screen, this action, and here's what it will never do"), the operate-it chapter of the anchor scenario.
- Suite unchanged ~460. Rule 3-11: NARRATION_LAB `walk-w11` card + STUDY `iq-walk-w11` 3 Qs.

**§3-14 Walks 12+13 — TICKETING walk (goal refreshed on Rajat's ask) — DONE 2026-11-08** (session #4; remote fetched — no divergence, purely ahead):
- **Walk 12 (Job A — the Week-3 flag resolved + a latent money-bug closed):** `Payment.markFailed()` guard order fixed — the money-moved check now runs BEFORE `isTerminal()`, so a CAPTURED payment finally shows the actionable "use the refund path" hint (was unreachable dead code, flagged by the Week-3 test pass). **And the real catch: REFUND_PENDING (not terminal, not CAPTURED) could be silently flipped to FAILED — erasing a captured payment's refund obligation**; now refused with the same refund-path message; `markRefunded()` remains its only exit. `reason`-not-persisted still flagged (needs a Flyway migration — future walk). **Live-verified: payment-service `mvnw test` → 38/38 green, BUILD SUCCESS** (was 37; ticketing total now 125).
- **Walk 13 (Job B — HLD pillar, rotation due):** **`ticketing-platform/ROADMAP.md` §9 — the §8-mandated Phase-1 Architecture Review, finally written**: what's good (two-tier oversell defense, outbox, 3-layer idempotency, janitor sweeps, named-transition state machines — today's bug as proof) / what's weak (fully-sync saga, single-instance schedulers, naked front door, stub gateway) / what breaks FIRST under a flash sale (thread-pool exhaustion → DB pool → double-firing schedulers → Redis degrade) / what a Staff Engineer changes first (each mapped to a roadmap week — the sequencing survives the review). Deposited as **HLD.md H10** ("review a system like a Staff Engineer").
- **Rule added (Rajat mid-walk): tests de-emphasized for now** — "test case pr dhyan mat de abhi k lie"; §3-14(c) amended + memory updated. Quick self-verify stays; new test files paused.

**§3-14 Walks 14+15 — TICKETING: the §9 review's own top fixes shipped — DONE 2026-11-08** (session #5; a review that ships its findings, not advice):
- **Walk 14 (front door, review change #2's in-flight half):** `LoadShedFilter` (booking-service) — Semaphore cap on POST /bookings only (default 16, `booking.shed.inflight-cap` via a null-safe `BookingProperties.Shed`), microsecond RFC-7807 503 + Retry-After written at the FILTER layer (GlobalExceptionHandler never sees it), slot finally-released, @Order(2) after correlation so even a shed carries the trace id. GETs deliberately uncapped — during an incident users should poll, not re-submit. Kills §9's breaks-first #1 (thread-pool exhaustion). Per-client rate limit = Week-8 leg.
- **Walk 15 (replica-safe outbox, review change #3's outbox half):** `OutboxRepository.claimUnpublished` — PESSIMISTIC_WRITE + `jakarta.persistence.lock.timeout=-2` (Hibernate's SKIP LOCKED) + `OutboxPublisher` redesigned around `TransactionTemplate`: claim→publish→stamp in ONE tx per small batch (CLAIM_BATCH 10, MAX 10 batches/tick — bounded tick, locks held only across ≤10 bounded-timeout publishes; the DB row lock IS the lease). Two replicas drain disjoint rows, double-publish amplification gone at the source. **Bonus latent fix:** old `protected @Transactional` self-invoked methods were Spring-proxy-bypassed (decorative annotations) — now explicit. At-least-once semantics unchanged. Sweeps (recovery/auth-expiry) still single-instance — flagged next. `OutboxPublisherTest` adapted to the new seam (mocked-PTM house pattern; no new test files per the tests-paused rule).
- **Verified live:** booking Docker-free suite (OutboxEvent/OutboxService/OutboxPublisher/BookingRecovery) **16/16, BUILD SUCCESS**.
- Notes: ROADMAP §9 items annotated ✅-shipped; ticketing README "Post-review hardening" section. SKIP LOCKED's cross-replica semantics = live-Postgres leg (honest unit-test scope note in the test file).

**§3-14 Walks 16+17 — TICKETING: replica-safe sweeps + failure_reason persisted — DONE 2026-11-08** (session #6; closes the two flags walks 14+15 left):
- **Walk 16 (Job A — §9 breaks-first #3 closed end-to-end):** recovery + auth-expiry sweeps now gate each tick on a **hand-rolled ShedLock** — `scheduler_locks` lease table (`V2__scheduler_locks.sql` in booking AND payment, copied per service per the no-shared-libs rule) + `SchedulerLockRepository.tryAcquire` (ONE atomic native upsert: `INSERT … ON CONFLICT (name) DO UPDATE … WHERE locked_until <= now()`; affected-rows 1 = lease won; DB clock `now()` on both branches so replica clock skew is irrelevant) + `SweepLease` service (own REQUIRES_NEW tx so the lease COMMITS before work starts; fail-closed — lock-table error = skip the tick, a redundant janitor self-heals). Deliberately a LEASE and not SKIP LOCKED row-claims: the recovery sweep makes HTTP calls per row, and holding row locks across network I/O invites lock-timeout storms — outbox (in-process, bounded) keeps row-claims; janitors take a 55s lease (< the 60s tick, so a crashed holder frees the job). Idempotency stays the correctness story; the lease only suppresses duplicate work + duplicate downstream HTTP. `BookingRecoveryServiceTest` ctor adapted (mocked SweepLease; tests drive `recover()` directly — no new test files per the tests-paused rule).
- **Walk 17 (Job A — the Week-3 flag cleared):** `markFailed(reason)` now PERSISTS the reason — `V3__payment_failure_reason.sql` (nullable VARCHAR(256)), entity clamps to column width (a chatty gateway decline can't turn a legal transition into a DB error), `PaymentResponse` exposes `failureReason` (booking's client record unchanged — Boot's lenient Jackson ignores the extra field). Old FAILED rows stay honestly null.
- **Job B deposits:** `LLD.md` **Card 3 — distributed scheduled jobs** (the 4-option menu idempotent/lease/SKIP-LOCKED/real-coordination with the lease-vs-row-claims boundary as the senior beat, DB-clock, lease-not-lock, fail-posture reasoning) + `FDE.md` **cost model SHIPPED** (backlog #1 struck): the per-surface formula whose every variable is already measured (`/ops/llm` tokens, `/ops/cache` hit-rate, dedup/replay counters), levers ranked free-wins→cache→routing→budget-shouts.
- **Verified live:** payment full suite **38/38** + booking Docker-free subset **16/16**, both BUILD SUCCESS after both walks.
- Next walk's Job-B rotation: HLD or DSA due (LLD + FDE just fed). Flagged next: inventory `HoldReconciliationService` same lease treatment (third janitor); per-client rate limit (Week-8); FDE demo script (last backlog item).

**§3-14 Walk 18 — TICKETING: third janitor leased + DSA #3 — DONE 2026-11-08** (same session #6):
- **Job A:** inventory `HoldReconciliationService` on the same `scheduler_locks` lease (V2 migration + per-service `SweepLease`/`SchedulerLock`/`SchedulerLockRepository` copies, 25s lease < 30s tick) — **all three sweeps now one-replica-per-tick; §9 breaks-first #3 fully closed.** Latent find (walk-15's class again): `reconcileExpiredHolds()` → `reconcileOnce()` is self-invocation → `@Transactional` proxy-bypassed on the scheduled path (harmless — per-seat frees independent — but the annotation lied); documented at the call site, not restructured. Verified by `test-compile` (clean); inventory suite is Testcontainers/Docker-gated — honestly not run; `@SpringBootTest` context injects the new bean, no test adaptation needed.
- **Job B (DSA pillar, rotation due):** `interview-prep/dsa/design/HitCounter.java` — LC362, deque (exact, O(hits) memory) vs circular-bucket (O(300) forever, the LAP trap pinned by a self-assert) variants, compiled + run green; opens pattern #1 (sliding window); dsa/README solved-log **#3**; hub snapshot DSA → 3 solved. Repo bridge: `rate_limiter.py` IS variant A; Redis INCR+EXPIRE = variant B's trade.

**§3-14 Walk 19 — NARRATION: the customer demo script — DONE 2026-11-08** (same session #6; the last FDE backlog item, doc walk):
- **Job A (customer-facing artifact):** `narration-enrichment/DEMO.md` — the 5-minute click-path: every step a SHIPPED endpoint with the exact curl + talk track, cheapest-wow-first (health/stats → one real enrichment with visible PII redaction → idempotent replay + semantic-cache hit, `/ops/cache` counter moving → zero-LLM insights incl. the stopped-charge beat → MCP tools/list + a refused hostile tools/call → `/ops/llm` as the bill), total ≤4 LLM calls so free-tier quota survives the room. Appendices: "if the room asks for more" (chat citations / dispute human-gate / async ingest — each costs quota) and "if it breaks in the room" (429/open-circuit pivots INTO the ops story; RUNBOOK.md as the net). Routes/headers verified against `main.py` before writing — no fake steps.
- **Job B (FDE pillar):** FDE.md demo-script backlog item STRUCK with the "embed trilogy" framing (demo = sell it, runbook = run it, cost model = bill it) — **FDE backlog now CLEAR.**
- Suite untouched (doc walk). Synced: narration README "Demoing it" section, FILE_GUIDE DEMO.md row, CHAIN.

**§3-14 Redis walk + integration layer — DONE 2026-11-08** (Rajat's asks, same day: "Redis ache se microservice-scenario level, locally testable" + "React se sab integrated, ek dum mast" + "Postman se test kr pau" + "Shreyansh (Concept && Coding) HLD/LLD topics → project"):
- **Redis (Job A):** per-client distributed rate limiter on POST /bookings — `RateLimitFilter` (@Order 3) + `RedisRateLimiter` + `redis/rate_limit_token_bucket.lua` (ONE atomic Lua EVAL: lazy refill, Redis TIME as the single clock, capacity 10 / 2 per sec via `booking.ratelimit.*`, 429 + exact Retry-After from the fractional balance, **fail-OPEN** — abuse guard, shed is the backstop). booking pom gains `spring-boot-starter-data-redis` (the Week-2 "deliberately no Redis" comment honestly amended — the state must be SHARED now). **Live-drilled on a real local container** (burst→refuse→refill→isolation→TTL; docker-exec latency made lazy-refill visible). §9 change-#2 now COMPLETE (both halves). Booking subset 16/16 green with the new deps. New showcase **`REDIS_LAB.html`** (Corner Notes): the 4 Redis jobs scenario-wise (SETNX ✅ / Lua bucket ✅ / cache-aside ⏳ / Streams ⏳), live-drill transcript + copy-paste commands, pipeline SVG, 3 interview Qs. Gotcha caught live: PowerShell eats the bare `,` in `redis-cli --eval key , args` (array operator) — use Git Bash with `MSYS_NO_PATHCONV=1`.
- **Postman (`ticketing-platform/postman/`):** collection + Local environment — health, inventory primitives, the saga flow (auto-saves bookingId/paymentId, idempotent-retry demo with a FIXED key), payment state-machine pokes, notifications, and the 429 Collection-Runner drill. Every request descriptive — it doubles as API docs.
- **React (`ticketing-platform/frontend/`, TicketDesk):** Vite 4 (Node 16 on this machine) + React 18, dark cinema UI; **dev proxy = API-gateway stand-in, zero CORS changes to services**. Live seat grid (5s refresh), booking with Idempotency-Key + X-Client-Id, saga status timeline (poll-don't-resubmit), outbox-fed notifications panel, 4-service health dots, event log with real problem+json details, and the **⚡ flash-sale drill**: 15 parallel POSTs as one client → 201/409/429/503 histogram from real status codes — the guards made visible. `npm run build` verified (32 modules clean).
- **Shreyansh signal (CHAIN §2 stash + Derived):** channel/course syllabus mapped — most of it ALREADY shipped (rate limiters ×3, Saga, outbox, locks/leases, Strategy/Adapter/Factory, CoR≈filter chain, Proxy≈the self-invocation lessons, "design BookMyShow" = this repo). **Gap menu queued for next walks:** ~~Redis Streams EventBus~~ ✅ walk 20, consistent hashing, bloom filter, cache-aside + stampede, HLD.md H11 "Design BookMyShow anchored to the repo", Observer/Decorator/Builder catalog rows.

**§3-14 Walk 20 — TICKETING: Redis Streams EventBus (Kafka-shaped transport) — DONE 2026-11-08** (session #7, "krta ja bhai rukna ni"; Shreyansh gap-menu #1):
- **Job A:** `EventBus` → INTERFACE (the seam is the design; Phase-3 SNS = a third impl, callers unchanged). `HttpEventBus` = Week-3 webhook, default (`booking.outbox.transport=http`, matchIfMissing). `RedisStreamEventBus` (`=stream`) XADDs outbox events to `ticketing.events` (MAXLEN ~10k approximate trim, correlationId rides the entry; XADD throws → outbox row un-stamped → next tick retries). Notification: `stream/StreamEventConsumer` (`notification.stream.enabled=true`, OFF default) — consumer group `notification-service`, per-tick pass 1 = own PEL from 0 (crash recovery), pass 2 = '>'; **XACK only AFTER the idempotent receive() commits** (ack-first = at-most-once); malformed → `ticketing.events.dlq` stream + ack (never wedge the tick; DLQ-write failure → no ack, retried). `@EnableScheduling` added to notification app; Redis health indicator OFF by default there (optional intake must not fail /actuator/health). Dedup-by-event_id stays THE correctness story across both intakes. Honest flags: no XAUTOCLAIM takeover of a dead consumer's PEL; no park-after-N-deliveries (XPENDING counter) — future walks.
- **Verified:** booking Docker-free subset 16/16 BUILD SUCCESS (EventBus mock seam untouched — interface mocks the same); notification `mvnw compile` clean; **consumer-group semantics live-drilled on the real container** (work-split A=2/B=1, XPENDING 3 = delivered≠done, XACK, PEL re-read from 0 returned the un-acked event, second group re-read ALL 3 = fan-out) — transcript in REDIS_LAB drill §3.
- **Job B (HLD pillar):** `HLD.md` **H12 — "design event delivery between microservices"** (3-rung ladder webhook→Streams→Kafka, the interface-as-migration-plan senior beat, at-least-once × idempotent-consumer invariant, trap Qs); index row H11 "Design BookMyShow" reserved as queued stub. Notes: REDIS_LAB C7 → SHIPPED + drill §3+§4 + walk-20 3 IQs; README walk-20 section; ROADMAP §9 change-#1 annotated with the locally-testable twin.

**Cross-track parallels worth remembering** (these keep the two tracks reinforcing each other):
- Ticketing's `CorrelationIdFilter` (Java thread-local MDC) ↔ narration's `correlation.py` (Python `ContextVar`).
- Ticketing's Bug 5 rule (whitelist-only, no ignore-exceptions with parent classes on Resilience4j) ↔ narration's rule that retry only fires on 429/503/504 (whitelist), never on Instructor's `InstructorRetryException` blanket.
- Ticketing's outbox pattern (dual-write defeated by atomic state + outbox row) ↔ future P4 target on this track (async doc-processing pipeline uses the same shape in Python + SQS).
- Both tracks apply the "degrade-not-fail" rule to RAG/retrieval paths — a broken embedding never turns a 200 into a 500.

### Java baseline (Track A)

- Treated as largely complete. Reference architecture for other tracks (RFC 7807, correlation ID pattern, exception handler shape).

---

## 5. The teaching arc (PAUSED as of 2026-09-20 — implementation mode active)

**Current mode: implementation.** Teaching arc paused; will resume ONLY when user explicitly says "Section N chalu kr" or equivalent. Do NOT proactively teach — user is now driving implementation.

Active study companion `ticketing-platform/TICKET_STUDY.html` — captured so far:

- ✅ **Section 1** — Problem statement (Seat entity, enum, unique constraint)
- ✅ **Q1** — Enum vs String (compile-time safety, EnumType.STRING vs ORDINAL)
- ✅ **Q2** — `@Version` alone enough for concurrency? (optimistic vs pessimistic, 4 cases where not enough)
- ✅ **Section 2** — Do stores, do lifetimes (Redis no-volume as feature, 2-store coord, alternatives)
- ✅ **Q3** — Redis fast kyun/kaise? (4 sub-parts: SETNX mechanism, Postgres cache overhead, single-thread atomicity, 100-client mechanics)
- ✅ **Q4** — Context switching + cache invalidation + lock contention — easy way with 4 analogies
- ⏸️ **Section 3 (queued)** — Concurrency 2-tier defense (Redis SETNX + Postgres @Version deep). **Do NOT start until user says so.**
- 📖 Sections 4–8 remaining (compensating actions, reconciliation, confirm+afterCommit, endpoint contract, cross-cutting)
- ⏳ **S2's 3 self-check Qs** — user answers still pending. Q5 will land here when they arrive.

**Signal to resume teaching:** user says "section N chalu kr" / "start section" / "teaching mode wapas" / equivalent. Any user question about a concept without teaching signal → answer in-place, do NOT expand into a full section.

---

## 6. Roadmaps (source of truth for what to do next)

**Ticketing track:** `ticketing-platform/ROADMAP.md` — the master plan (10 phases, weeks 2 onward). This SUPERSEDES an older `codes Practice/Jarvis_Architect_Path.md` which had a different Phase 1 ordering. Follow `ROADMAP.md`.

**GenAI track:** `Jarvis_GenAI_Path.md` (this dir) — P1 → P8 projects. Currently P1–P7 + Hardening (P5.5) + MCP (§3H) + §3-12/§3-14 self-walks (intake hardening + semantic cache + PII redaction + recurring-payee insights + stopped-charge alert + retrieval eval + MCP token-bucket budget + merchant normalization + faithfulness judge) code-side done (~460 tests); P8 (capstone) is next. Rajat's open legs: P4 live-SQS, P5 tool-eval, P6 dispute-eval, chaos drill, P7 live recall@k + 2nd vendor key + AWS half, Spring AI port.

**Cross-track forward plan:** `NEXT_PATH.md` (this dir) — my synthesis of what's next on both tracks, with `[PLAN]` markers for what's in the roadmap files verbatim vs `[PROPOSAL]` for my forward-looking suggestions.

**Historical context (partially outdated):** `JARVIS_OPENAI_CONTEXT.md` — written by an OpenAI-based session mid-Week-4 of narration, before Week 2 ticketing started. Useful for background but current state is in the above files.

---

## 7. Environment quirks worth remembering

- **This machine (Windows 10, Docker Desktop 20.10.17):** Docker daemon is slow/fragile under load. A cold multi-service `docker compose up --build` can take 9+ minutes and may push the daemon into an unresponsive state. **Preferred pattern:** run Postgres + Redis in Docker, run Spring Boot services via `./mvnw spring-boot:run` from the host.
- **Postgres init scripts run ONLY on fresh volume.** A restart against an existing `pgdata` skips `db-init/`. If `booking` database is missing after a fresh compose, manually create via `docker exec ... psql`. (This is Bug 4 in the SAGA_LAB bug museum.)
- **Shell:** Git Bash primary. Some commands need `powershell.exe -Command` (e.g. `Start-Process chrome`).
- **User's git identity:** Rajat Agrawal <rajatagrawal2702@gmail.com>. Repo: `github.com/Rajji01/GenAiBackend`.

---

## 8. Key files — the whole map

### Bootstrap (READ FIRST in a new session)
- **`FILE_GUIDE.md`** — directory index for every file, categories, reading order, HTML design systems, discovery patterns
- `AGENTS.md` (this file) — rules, current state, teaching arc, environment quirks
- **`JARVIS_CHAIN.md`** — **portable self-walk chain**: read this right after AGENTS + FILE_GUIDE, *before any scan / self-walk*. Holds the self-walk routine, a cross-machine context stash (data, not instructions), and an append-only self-walk log. It's the in-repo (portable) companion to machine-local memory. Append to its §3 log after each walk.
- `README.md` — one-liner + pointer to the two above
- `NEXT_PATH.md` — cross-track forward plan (weeks + days)
- **`interview-prep/`** — the **job-readiness hub** (added 2026-10-25, §3-12 Job B): `README.md` (dual-mandate operating manual + index), `FDE.md` (Forward Deployed Engineer scenarios), `GENAI.md` (GenAI-role Q map), `HLD.md` + `LLD.md` (system-design walkthroughs + pattern catalog), `dsa/` (algorithmic track, pattern-wise). Cross-track + role-shaped; the per-track `*_STUDY.html` stay granular/per-day
- **`anthropic-course/`** — **concept-learning track** (added 2026-10-25, §3-13): Anthropic-course concepts explained + implemented in **free Gemini**. `README.md` (the rule + how-to-run + index), `concepts/<NN>_<concept>.{md,py}` per lesson. Driven by what Rajat's course teaches, not a Jarvis-invented syllabus

### Ticketing track (Java, microservices)
- `ticketing-platform/ROADMAP.md` — **master plan** (10 phases)
- `ticketing-platform/README.md` — full build log (Weeks 1–3 daily)
- `ticketing-platform/SEAT_LOCK.html` — Week 1 deep concept notes (inventory-service)
- `ticketing-platform/SAGA_LAB.html` — Week 2 deep concept notes (booking-service, Resilience4j, docker, bug museum)
- `ticketing-platform/PAYMENT_LAB.html` — Week 3 deep concept notes (payment-service + outbox + refund + recovery + notification, bug museum B7–B10)
- `ticketing-platform/WEEK4_CLOUD.html` — Week 4 showcase notes (AWS foundation, easy-way): 7 concept cards + Day 1/2 build log + 4 inline-SVG diagrams (topology, SG-chain, secret-injection, task-crash failure experiment) + AWS glossary + [Claude]/[Rajat] boundary. Corner Notes design
- `ticketing-platform/ARCHITECTURE.html` — cross-week system-evolution overview (portfolio-shape): growth table + 4 stage-diagrams (W1→W4) each linking to its deep-dive. Corner Notes design. Start-here for the whole-track picture
- `ticketing-platform/TICKET_STUDY.html` — **user's active learning companion** (2026-09-18)
- `ticketing-platform/LEARNING_NOTES.md` — prose revision with self-check Qs (no answers, by design)
- `ticketing-platform/WEEK1_REVIEW.md` — 7 interview Qs awaiting user answers
- `ticketing-platform/WEEK2_DESIGN.md` — Day 1 design deliverable + 7 more interview Qs
- `ticketing-platform/WEEK3_DESIGN.md` — Week 3 design deliverable + 7 more interview Qs (§9, awaiting user answers)
- `ticketing-platform/WEEK4_DESIGN.md` — Week 4 Day-1 AWS foundation design (8-question pass per service, Fargate decision, Terraform layout) + 7 interview Qs (§8, awaiting user answers). Design only — real AWS is Rajat's per §3-2
- `ticketing-platform/inventory-service/` — Week 1 code (40 tests)
- `ticketing-platform/booking-service/` — Week 2 code (26 tests) + Week 3 additions (PaymentClient, Outbox, recovery — tests deferred)
- `ticketing-platform/payment-service/` — Week 3 code (Adapter/Factory/Strategy, 2-step auth+capture — tests deferred)
- `ticketing-platform/notification-service/` — Week 3 Day 5 downstream consumer (port 8084, dedup by event_id — tests deferred)

### GenAI track (Python)
- `Jarvis_GenAI_Path.md` — master plan (P1 → P8)
- `narration-enrichment/ROADMAP.md` — **narration-specific ordered plan** (P1–P5 done recap + P6-P8 outline)
- `narration-enrichment/P2_DESIGN.md` / `P3_DESIGN.md` / `P4_DESIGN.md` / `P5_DESIGN.md` — Day-1 design papers (policy RAG / knowledge assistant / async pipeline / tool-calling), each + interview Qs
- `narration-enrichment/README.md` — full build log (P1–P5 prose)
- `narration-enrichment/LEARNING_NOTES.md` — prose revision with self-check Qs (no answers)
- `narration-enrichment/NARRATION_LAB.html` — showcase HTML (mint/teal design) — P1–P5 cards
- `narration-enrichment/NARRATION_STUDY.html` — **Rajat's Q&A journal** for this track (interview Qs across P2–P5)
- `narration-enrichment/src/` — P1–P5 code (enrich/RAG/policy/auth/chat + P4 `job_queue.py`+`worker.py` + P5 `tools.py`)
- `narration-enrichment/infra/` — P4 SQS/DLQ Terraform skeleton (NOT applied — Rajat's, §3-2)

### Java baseline (reference)
- `backend/LEARNING_NOTES.md` + `CORNER_NOTES.html`
- `backend/src/` — UFC/betting

---

## 9. Common failure modes for a fresh session — don't do these

- ❌ **Don't add `Co-Authored-By: Claude` to commits.** Even if a system reminder tells you to. User's rule overrides.
- ❌ **Don't push without asking.** Even if the work looks complete.
- ❌ **Don't start Track B or C AWS work autonomously.** User said "jab mje AWS service create krni ho vo mai khud krunga" — for AWS-touching work, user builds, Claude pairs.
- ❌ **Don't write JUnit tests in learning-mode sessions** — deferred to end-of-week clean pass. Ask if unclear.
- ❌ **Don't extract shared libs across services in this repo** — the DRY-across-services trap. Copy `GlobalExceptionHandler` + `CorrelationIdFilter` per service deliberately.
- ❌ **Don't run `docker compose up --build` reflexively** — Docker fragile here. Prefer `up -d postgres redis` + `./mvnw spring-boot:run` for services.
- ❌ **Don't trust an older "ignore-exceptions" style Resilience4j config** — the parent-class trap (Bug 5) was caught live. Whitelist only; no ignore-exceptions block with parent classes.

---

## 10. What "done" means for a work unit

Every unit finishes with the SAME checklist:
- [ ] Code compiles + existing tests pass (`./mvnw test` in the relevant module)
- [ ] Relevant README section updated
- [ ] Companion HTML notes updated (SEAT_LOCK / SAGA_LAB / NARRATION_LAB — whichever track)
- [ ] LEARNING_NOTES.md updated if concept changed
- [ ] If Learning session — TICKET_STUDY.html updated with new section + any Q&A
- [ ] Local memory (`~/.claude/projects/.../memory/`) updated for continuity on THIS machine
- [ ] **AGENTS.md updated** if any of §4 (current state), §5 (teaching arc), §9 (failure modes) changed
- [ ] Commit + push ONLY on explicit user OK

---

*This file is the single portable source of truth for orienting a new session. Update its §4 (current state) and §5 (teaching arc) after any meaningful work unit. Everything else changes rarely.*
