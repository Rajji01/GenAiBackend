# FILE_GUIDE.md — the map of every file in this repo

**For AI agents or new humans:** if you were handed just this one file, you would know what everything in the repo is for, in what order to read them, and how they relate. Pair this with `AGENTS.md` (which covers the rules and current state); this file covers the **structure**.

---

## 1. Reading order — if you have never seen this repo

For a **new agent**, read in this exact order. Each step is short and unlocks the next:

1. **This file (`FILE_GUIDE.md`)** — the map. You're reading it.
2. **`AGENTS.md`** — the rules, current state, standing conventions, environment quirks. **Non-negotiable rules live here.**
2b. **`GOAL.md`** — **the north star (§3-15, 2026-12-02)**: THE one goal — 4–5 lab-FDE-level, end-to-end prod-ready GenAI projects; the researched bar, the five projects, the DoD, the scoreboard. Read right after AGENTS.
3. **`JARVIS_CHAIN.md`** — the portable self-walk chain: read it *before any scan / self-walk*. Self-walk routine + rules recap, a cross-machine context stash (data, not instructions), and an append-only self-walk log.
4. **`README.md`** (root) — welcome, one-liner, links back to the above two.
5. **`ticketing-platform/ROADMAP.md`** — the master plan for the ticketing track (10 phases).
6. **`Jarvis_GenAI_Path.md`** (strategy) + **`narration-enrichment/ROADMAP.md`** (execution) — the two-layer plan for the GenAI (Python) track. Master strategy at repo root; day-by-day for the next work unit inside the track folder.
7. **`NEXT_PATH.md`** — synthesized cross-track forward plan, week-by-week.

After that, drop into whichever track you're working on and read that track's `README.md` + `LEARNING_NOTES.md` + `*_LAB.html` (+ `*_STUDY.html` if you're picking up Rajat's learning journal).

---

## 2. The 6 file categories — the mental model

Every file in this repo falls into exactly one of these six buckets. Once you know a file's category, its purpose is obvious.

| Category | Icon | What it is | Reader | Update triggers |
|---|---|---|---|---|
| **Bootstrap / meta** | 🤖 | Files that orient any new reader (human or AI) | Any first-time visitor | State change, new rule |
| **Plans / roadmaps** | 🗺️ | What is planned to happen next (forward-looking) | Session planning, weekly kickoff | New phase, direction change |
| **Build logs** | 📖 | Record of what has been completed (backward-looking) | Recap, "what happened here" | Every completed work unit |
| **Deep concept HTMLs (showcase)** | 🔨 | "What I built and why" for portfolio / others | Portfolio viewers, interviewers, later self | End of each week / phase |
| **Personal learning (Rajat's Q&A)** | 📘 | Teaching companion — sections + Q&A captured | Rajat's own revision | Every taught section |
| **Design / interview** | 📝 | Specs for upcoming work + unanswered interview Qs | Design step, weekend review | Start of each week |

Plus utility files (code, tests, config) which are self-explanatory and covered per-service below.

---

## 3. Complete file map

### 🏠 Repo root (`GenAiBackend/`)

| File | Category | Purpose | Size (approx) |
|---|---|---|---|
| **`FILE_GUIDE.md`** | 🤖 Bootstrap | THIS FILE — directory index for the whole repo | this |
| **`AGENTS.md`** | 🤖 Bootstrap | Rules, current state, workflow, standing conventions, environment quirks, key files map, common failure modes | ~12 KB |
| **`GOAL.md`** | 🤖 Bootstrap | **THE north star (§3-15)** — the one goal (4–5 lab-FDE-level prod-ready projects), researched bar, five projects + prod-ready DoD + scoreboard | — |
| **`HOW_TO_RUN.md`** | 🤖 Bootstrap | **The master runsheet (§3-16, 2026-12-30)** — per project: prereqs → test → run → poke → paid legs, copy-paste commands, FREE/🔑/☁️ marked. Rajat opens any project cold and knows how to run+test it. **Updated the same walk any runnable surface changes** | — |
| **`evalops/`** | 🧪 P-IV project | **EvalOps (GOAL P-IV, P0–P6 SHIPPED + P7 prepped, walks 140–150; publish = Rajat's `PUBLISH.md` boxes)** — `BLUEPRINT.md` (market/wedges/phases) + `EVALOPS_BLUEPRINT.html` (visual pitch) + `P-IV_DESIGN.md` (P0 freeze) + `src/evalops/` (engine: registry/runner/scorers/fail-closed gate/CLI + calibration-gated judges + mining/export + `compare` bootstrap stats + `report` static HTML) + `action.yml` (composite GitHub Action, live-executed in narration CI) + `PUBLISH.md` (Phase-7 runsheet) + `EVALOPS_LAB.html` (per-walk build notes w/ diagrams) + `README.md` (quickstart + build log) | 60 |
| **`deep-research/`** | 🤖 P-II project | **Deep-Research Multi-Agent Worker (GOAL P-II, CODE-SIDE COMPLETE 🏁 walks 151–160 + polish w179 RUNBOOK / w183 tool-result clearing — 77 tests)** — `P-II_DESIGN.md` (P0 freeze: 10 frozen decisions — context-isolated orchestrator-worker, trail-is-memory, 3 budgets, earned citations, conflicts-surfaced, EvalOps customer #2) + `src/deep_research/` (P1 trail store + CAS budgets; P2 role-scoped tools behind one door + data-framing; P3 planner with deterministic fallback; P4 executor — crash-safe sub-agent loop, single-writer resume via CAS executor_token + explicit steal; P5 synthesizer — zero tools + earned citations verified in code; P6 critic — verdicts in code, conflicts surfaced never blended + `eval/evalops/` goldens gated in CI (EvalOps customer #2); P7 live providers + CLI ask/resume/show/list/check-providers — **P0–P7 code-side COMPLETE**; own uv project, day-1 CI) + `RESEARCH_LAB.html` (per-walk Hinglish notes, indigo palette) + `README.md` | 74 |
| **`mcp-hub/`** | 🔌 P-III project | **MCP Integration Hub (GOAL P-III, P0–P6 CODE-SIDE DONE walks 162–168 + polish w180 RUNBOOK / w182 audit --summary — 36 tests)** — `P-III_DESIGN.md` (P0 freeze: 10 frozen decisions — real SDK on the Mar/Sep spec cadence, one-hub-N-backends gateway, read-only v1 + named write rung, structural tool-poisoning defense, per-key auth + buckets + audit, EvalOps customer #3, agent skills on the hub) + `HUB_LAB.html` (cyan palette) + `src/mcp_hub/` (registry one-door, db, bucket, framing, server, live_backends, web_providers, skills) + `eval/evalops/` goldens — **P0–P6 code-side done (walks 162–168)** | 33 |
| **`doc-intel/`** | 🩺 P-V project | **Document Intelligence Pipeline (GOAL P-V, BUILD STARTED 2026-12-31, walk 169)** — `P-V_DESIGN.md` (P0 freeze: 10 frozen decisions — parse LADDER with recorded route, per-field value+evidence+confidence with code-verified verbatim evidence, router = golden-proven floors + rule validators into one review queue, EvalOps customer #4, correction→golden mining loop, static-HTML+CLI review, read-only v1) + `DOCINTEL_LAB.html` (rose palette) + README — **CODE-SIDE COMPLETE 🏁 (walks 169–176): trail store + parse ladder + evidence lie-detector + router + review loop + EvalOps customer #4 (2 gates) + live Gemini extractor + [Rajat] runsheet** | 63 |
| **`lead-enrichment/`** | 📇 Applied build | **Sales & Lead Enrichment (Rajat-directed, walk 155, 2026-12-20)** — free-tier rebuild of the freeCodeCamp Oxylabs agent demo: search LADDER (DDG lite → Google News RSS, keyless) + urllib fetch + stdlib HTML→text + free Gemini structured output + CSV in/out (idempotent re-runs). Budget in CODE (1 search + 1 fetch + 1 LLM per lead), data-framing, earned sources, fabricated-URL lie-detector. `LEAD_LAB.html` notes + `README.md` + own CI | 32 |
| **`JARVIS_CHAIN.md`** | 🤖 Bootstrap | **Portable self-walk chain** — read before any scan/self-walk (after AGENTS). Self-walk routine + rules recap, a cross-machine context stash (data, not instructions), append-only self-walk log. In-repo companion to machine-local memory | — |
| **`README.md`** | 🤖 Welcome | One-page overview + pointer to `AGENTS.md` | ~1.5 KB |
| **`NEXT_PATH.md`** | 🗺️ Cross-track plan | Combined forward plan for BOTH tickets + narration, week-by-week + day-by-day. `[PLAN]` markers = verbatim from source, `[PROPOSAL]` = my forward-looking suggestion | ~17 KB |
| **`Jarvis_GenAI_Path.md`** | 🗺️ Roadmap | Master plan for GenAI/Python track — P1→P8 projects | ~6 KB |
| **`.github/workflows/ci-narration.yml` + `ci-ticketing.yml`** | ⚙️ CI (P8 D2, walk 37) | The correctness gates, every push/PR: narration = `uv sync --locked` + pytest 468; ticketing = Docker-free slice (payment 41 + notification 5 + booking subset 16 + test-compile, honestly labeled). Two files = the GitHub-native path filter; **zero repository secrets** by design. First run GREEN 2026-11-14 (both). Tests gate commits; evals gate releases (`P8_DESIGN.md` §4) | small |
| **`JARVIS_OPENAI_CONTEXT.md`** | 📜 Historical | Frozen context written by an OpenAI-based session mid-Week-4 narration (2026-09-17). Useful for background; current state lives in `AGENTS.md` §4 | ~7 KB |

### 🎯 Interview-prep hub (`interview-prep/`)

Added 2026-10-25 per **AGENTS.md §3-12** (the dual-mandate self-walk). Cross-track, **role-shaped** job-readiness prep — distinct from the per-track `*_STUDY.html` which stay granular/per-day. Every self-walk deposits ≥1 artifact here, rotating the 4 pillars.

| File | Category | Purpose |
|---|---|---|
| **`interview-prep/README.md`** | 🎯 Prep hub | The operating manual: the dual mandate (Job A harden-as-prod + Job B mine-artifacts), the 4 pillars, how they relate to the STUDY files, the status snapshot + index |
| **`interview-prep/FDE.md`** | 🎯 Prep (FDE) | Forward Deployed Engineer: what an FDE is, the anchor fintech-deployment scenario (mapped to P2–P6), scenario bank, backlog (cost model, runbook, demo script) |
| **`interview-prep/GENAI.md`** | 🎯 Prep (GenAI) | GenAI-role Qs in interview shape: what's-asked ↔ what's-built topic map, the "hard bug" bank (real live-caught), backlog. Links down to `NARRATION_STUDY.html` |
| **`interview-prep/GENAI_STUDY.html`** | 🎯 Prep (GenAI, study layer) | Basics→advanced GenAI interview companion (2026-11-11): 4 levels × 24 cards — easy-Hinglish + inline-SVG diagrams + tables + dry-runs (RRF/recall@k/cosine arithmetic) + "interview mein bol" one-liners + repo anchors |
| **`interview-prep/HLD.md`** | 🎯 Prep (HLD) | System-design walkthrough index (per phase); the drafted "design a RAG system"; estimation drills |
| **`interview-prep/LLD.md`** | 🎯 Prep (LLD) | Design-pattern catalog mapped to real repo files (Strategy/Adapter/Factory/Outbox/State machine/Circuit breaker…) + design prompts + SOLID backlog |
| **`interview-prep/dsa/README.md`** | 🎯 Prep (DSA) | DSA track plan — pattern-wise (12 patterns, suggested order, repo echoes), the method, the solved log (7 solved: `design/` LRU, Top-K, HitCounter, ConsistentHashRing, BloomFilter; `intervals/` MergeIntervals; `binarysearch/` RotatedSearch — all Java, run-verified `java -ea`) |

### 🎓 Anthropic-course track (`anthropic-course/`)

Added 2026-10-25 per **AGENTS.md §3-13** (reactive / trigger-only — runs only when Rajat feeds a course concept). Anthropic-course concepts taught WITH implementation in **both Claude and free Gemini**; keys read from `narration-enrichment/.env` (gitignored) via an absolute path.

| File | Category | Purpose |
|---|---|---|
| `anthropic-course/README.md` | 🎓 Course hub | The rule (both Claude+Gemini), how-to-run, lessons index |
| `anthropic-course/INTERVIEW.md` | 🎓 Course prep | **ONE common** interview-Q file across all lessons (2 easy + 1 conceptual each) |
| `anthropic-course/JOURNAL.md` | 🎓 Course log | **ONE common** issues journal: what broke · why · fix |
| `anthropic-course/PRACTICE.md` | 🎓 Course practice | Tasks Rajat builds + Jarvis verifies (acceptance boxes); Section 1 = L01–06. Solutions in `anthropic-course/practice/` |
| `anthropic-course/requirements.txt` | ⚙️ Config | Deps for a plain interpreter (`anthropic`, `google-genai`, `python-dotenv`) |
| `anthropic-course/concepts/<NN>_<concept>.md` | 🎓 Explainer | Per-lesson concept + Claude↔Gemini mapping + project tie-in |
| `anthropic-course/concepts/<NN>_<concept>_claude.py` | Code | Runnable Claude (native `anthropic` SDK) |
| `anthropic-course/concepts/<NN>_<concept>.py` | Code | Runnable Gemini port (`google-genai`) |

Lessons so far: 01 first request · 02 multi-turn · 03 system prompts · 04 temperature · 05 streaming.

### 🎫 Ticketing track (`ticketing-platform/`)

**Top-level docs:**

| File | Category | Purpose |
|---|---|---|
| **`README.md`** | 📖 Build log | Full week-by-week + day-by-day daily entries. "What has been completed" |
| **`ROADMAP.md`** | 🗺️ Master plan | 10 phases (Weeks 2 → 15+). "What is next." SUPERSEDES `codes Practice/Jarvis_Architect_Path.md` |
| **`WEEK1_REVIEW.md`** | 📝 Interview Qs | 7 interview questions for Week 1 close-out. Rajat's own answers pending. |
| **`WEEK2_DESIGN.md`** | 📝 Design + Qs | Day 1 design deliverable (state machine, orchestration case, saga design, API contract, sequence diagrams) + 7 more interview questions |
| **`WEEK3_DESIGN.md`** | 📝 Design + Qs | Day 1 deliverable for Week 3 (payment-service state machine, Adapter/Factory/Strategy, outbox pattern, saga rollback failure matrix, dangling recovery, sequence diagrams) + 7 more interview questions |
| **`WEEK4_DESIGN.md`** | 📝 Design + Qs | Day 1 deliverable for Week 4 (AWS foundation — topology, 8-question framework per service VPC/IAM/ECR/ECS-Fargate/ALB/RDS/Secrets Manager, Fargate-vs-EC2-vs-Lambda decision, Terraform module layout, deploy sequence, failure experiment) + 7 interview questions. **Design only — real AWS resources are Rajat's per §3-2** |
| **`LEARNING_NOTES.md`** | 📖 Prose revision | Prose deep notes with self-check questions at end of each section. **No answers by design** — revision tool |
| **`SEAT_LOCK.html`** | 🔨 Showcase HTML | Week 1 (`inventory-service`) deep concept + build log. Corner Notes design (cream/amber). **2 inline-SVG diagrams** (2-store topology; compensating-action sequence — added 2026-09-30) |
| **`SAGA_LAB.html`** | 🔨 Showcase HTML | Week 2 (`booking-service`) deep concept + build log. Same Corner Notes design. Includes Day 4 LIVE EVIDENCE card with real terminal output + 6-entry bug museum. **1 inline-SVG diagram** (saga forward-path + compensation to FAILED — added 2026-09-30) |
| **`WEEK4_CLOUD.html`** | 🔨 Showcase HTML | Week 4 (AWS foundation) easy-way notes. Corner Notes design. 7 concept cards + Day 1/2 build log + **4 inline-SVG diagrams** (topology, SG-chain, secret-injection, task-crash failure experiment) + AWS glossary + the explicit [Claude]/[Rajat] boundary. Design/skeleton only — no AWS resources |
| **`REDIS_LAB.html`** | 🔨 Showcase HTML | Redis-in-this-platform, scenario-wise: SETNX seat locks ✅, Lua token-bucket limiter ✅, cache-aside + stampede ✅, Streams EventBus + takeover/poison ✅, **virtual waiting room ✅ (C8, walk 43)** — live-drill transcripts §1–6 + the §7 waiting-room drill recipe + 15 interview Qs. Corner Notes design |
| **`ticketing-platform/RUNBOOK.md`** | 📝 Ops one-pager | The ticketing on-call runbook (walk 48, narration RUNBOOK's track-C twin): first-5-minutes triage + 10-row symptom→check→action over shipped endpoints/logs/redis-cli + "what this platform will NOT do" + the escalation packet |
| `postman/` | 🔌 API testing | Postman collection + Local environment for all 4 services: health, inventory primitives, the saga flow (auto-captures ids, idempotent-retry demo), payment state-machine pokes, notifications, the 429 Collection-Runner drill. Import both, select "Ticketing Local", Send |
| `frontend/` | 🖥️ React UI | **TicketDesk** — Vite 4 + React 18 dark SPA driving the real stack through a dev proxy (zero CORS): seat grid, saga status timeline, outbox notifications, health dots, ⚡ flash-sale drill rendering the 201/409/429/503 histogram live. `npm install && npm run dev` → :5173 (see its README) |
| **`ARCHITECTURE.html`** | 🔨 Showcase HTML | **Cross-week system-evolution overview** (portfolio-shape, added 2026-09-30). Corner Notes design. The whole track on one page: growth table + 4 stage-diagrams (W1 inventory → W2 +booking saga → W3 +payment/outbox/notify → W4 +AWS) each linking to its deep-dive. Start here for the big picture |
| **`PAYMENT_LAB.html`** | 🔨 Showcase HTML | Week 3 (`payment-service` + outbox + refund + recovery) deep concept + build log. 10 concepts, 4 days, 4-entry bug museum (Bugs 7-10), LIVE EVIDENCE card, task ledger, decision log, tech glossary, **+ 2 inline-SVG diagrams (outbox at-least-once flow, recovery decision tree)** (added 2026-09-30). Corner Notes design. |
| **`TICKET_STUDY.html`** | 📘 Personal learning | Rajat's Q&A journal. Sections + questions + answers captured from live teaching. **Distinct from showcase HTMLs** — this is study/revision, not portfolio |

**Config / deployment:**

| File | Purpose |
|---|---|
| `docker-compose.yml` | Local stack: Postgres + Redis + inventory-service + booking-service. One command up |
| `.env.example` | Template for `.env`. DB credentials, port overrides, inventory base URL |
| `db-init/create-*-db.sh` | Init scripts that create the per-service Postgres databases on the shared server. **Only runs on fresh volume** — see AGENTS.md §7 for the trap. Post-Week-3: schema-within-a-database is now owned by Flyway, but these scripts still create the empty databases themselves |
| `<service>/src/main/resources/db/migration/V*__*.sql` | **Flyway migrations** (2026-09-20 hardening). Every service uses `ddl-auto: validate` + Flyway. Add new migrations as `V<N+1>__<snake_desc>.sql`; never edit a shipped V1. See AGENTS.md §3 rule 10 |

**Services:**

- **`inventory-service/`** — Week 1's Spring Boot service (seats, holds, availability, confirm). Complete + tested + committed.
- **`booking-service/`** — Week 2's saga orchestrator + Week 3 additions (PaymentClient, Outbox, BookingRecoveryService, refund path, EventBus HTTP push, correlation-id-in-outbox-row fix).
- **`payment-service/`** — Week 3's service (Adapter+Factory+Strategy for payment methods, 2-step auth+capture, refund lifecycle). Committed + live-verified.
- **`notification-service/`** — Week 3 Day 5's downstream consumer (port 8084). POST /notifications/receive webhook + read endpoints. Committed + live-verified end-to-end.

**`infra/terraform/`** (Week 4 Day 2, new) — ⚙️ IaC skeleton for the AWS foundation: VPC/SG/IAM/ECR/RDS(Multi-AZ)/Secrets/ALB/ECS-Fargate as Terraform. **Authored by Claude, NOT applied, NOT locally validated** (no terraform binary here). Real `apply` + resource creation is Rajat's (§3-2). See `infra/terraform/README.md` for the apply flow and `WEEK4_DESIGN.md` for the why.

Each service directory has the standard Maven layout:
- `pom.xml`, `mvnw`, `mvnw.cmd`, `.mvn/` — build
- `Dockerfile`, `.dockerignore` — containerize
- `README.md` — dev-facing service doc (API surface, config keys, run instructions, package layout)
- `src/main/java/com/ticketing/{inventory,booking,payment}/**` — source
- `src/main/resources/application.yml` — config
- `src/test/java/**` — tests (all four services covered since the Week 3 JUnit clean-pass, commit `3344957`)

**Booking-service Week 3 packages:**
- `outbox/` — `OutboxEvent`, `OutboxRepository`, `OutboxService` (write within tx), `OutboxPublisher` (`@Scheduled` drain), `EventBus` (stub, will become SNS in Phase 3)

**Test count check (Week 3 JUnit clean-pass DONE 2026-09-30, commit `3344957` — 124 ticketing tests total):**
- `inventory-service`: 40 tests green
- `booking-service`: **42 tests green** — 26 baseline + 16 new Week 3 (`OutboxEventTest` 3, `OutboxServiceTest` 3, `OutboxPublisherTest` 4, `BookingRecoveryServiceTest` 6). New ones are pure Mockito; the baseline still uses Testcontainers
- `payment-service`: **37 tests green** — pure JUnit/Mockito, no Testcontainers (Docker-free by design, §7). `PaymentStateMachineTest` 13, `PaymentGatewayFactoryTest` 2, `UPIAdapterTest` 5, `PaymentServiceTest` 17
- `notification-service`: **5 tests green** — `NotificationServiceTest` (dedup fast+race paths + malformed-payload degrade). Mockito + real ObjectMapper, no Testcontainers

### 🐍 Narration track (`narration-enrichment/`)

Python/FastAPI/Gemini/Instructor/RAG track. **P1–P7 + Hardening arc P5.5 (code-side) done — 360 tests green. Rajat's open legs: P4 live-SQS (rule 3-2), P5 tool-eval + P6 dispute-eval + chaos drill + P7 recall@k/second-vendor/AWS-half (rule 3-6/3-2), Spring AI port. Then P8 (see `ROADMAP.md`).**

| File | Category | Purpose |
|---|---|---|
| `README.md` | 📖 Build log | Week-by-week daily entries + engineering-decisions section |
| `ROADMAP.md` | 🗺️ Track roadmap | **Narration-specific ordered plan** — P1 done recap with commit refs + P2 day-by-day plan + P3-P8 outline. Complements the generic `Jarvis_GenAI_Path.md` at repo root (2026-09-20) |
| `P2_DESIGN.md` | 📝 Design + Qs | Day 1 design paper for P2 (Transaction + policy RAG) — data model, chunking strategy, S3+SQLite split, citation contract, failure matrix, sequence diagrams + 6 interview Qs (2026-09-20) |
| `P3_DESIGN.md` | 📝 Design + Qs | Day 1 design paper for P3 (Knowledge assistant) — auth model, chat session/turn schema, memory strategy, grounding + earned citations, eval-as-a-system + 6 interview Qs (2026-09-20) |
| `P4_DESIGN.md` | 📝 Design + Qs | Day 1 design paper for P4 (async ingestion) — API+Worker split, job-row-is-truth, queue abstraction, 3-layer idempotency, DLQ-vs-DEAD, backpressure + 6 interview Qs (2026-10-04) |
| `P5_DESIGN.md` | 📝 Design + Qs | Day 1 design paper for P5 (tool calling) — whitelist registry, typed args, bounded loop + forced-final, earned tool-trail, probabilistic-vs-structural injection defence + 6 interview Qs (2026-10-04) |
| `P6_DESIGN.md` | 📝 Design + Qs | Day 1 design paper for P6 (agentic disputes) — the when-NOT-to-agent framework, dispute state machine, checkpoint-then-execute, dual budgets, structural human gate, LLM-as-judge honesty rules + 6 interview Qs (2026-10-10) |
| `P7_DESIGN.md` | 📝 Design + Qs | Day 1 design paper for P7 (multi-model platform) — hybrid BM25+RRF retrieval, LlmCall telemetry + budget, per-surface routing + narrow fallback chain + 6 interview Qs (2026-10-20) |
| `P8_DESIGN.md` | 📝 Design + Qs | Day 1 design paper for P8 (capstone = the DELIVERY arc, not a feature arc; §3-14 walk 36, 2026-11-14) — gap audit, zero-secret 2-job CI, the tests-gate-commits/evals-gate-releases line, compose-worker + free-surface smoke, [Claude]/[Rajat] table + 6 interview Qs |
| `PROD_HARDENING.md` | 📝 Design + Qs | The Hardening arc's paper (2026-10-18) — 10-class prod failure catalog (Netflix/Stripe/AWS post-mortem shapes) mapped solved-where / built-now / out-of-scope + circuit breaker, idempotency keys, load shedding, chaos designs + 6 interview Qs |
| `infra/` | ⚙️ IaC | SQS queue + DLQ Terraform for P4 — authored [Claude], **applied [Rajat]** (rule 3-2); NOT applied/validated yet, flagged in `infra/README.md` |
| `LEARNING_NOTES.md` | 📖 Prose revision | Self-check Qs, no answers |
| `RUNBOOK.md` | 📝 Ops one-pager | The customer on-call runbook (§3-14 Walk 11, the FDE hand-off artifact): first-5-minutes triage + 10-row symptom→check→action over the SHIPPED ops endpoints (`/health`, `/stats`, `/ops/llm`, `/ops/ingest`, `/ops/cache`, correlation ids, eval gates) + the "will NOT do" list |
| `postman/` | 🖱️ Click-path (walk 60) | DEMO.md's self-serve twin: 17 requests / 5 folders, quota honesty in the folder names (only folder 2 spends); requests-as-documentation |
| `DEMO.md` | 📝 Demo script | The 5-minute customer-room click-path (§3-14 Walk 19): exact curls + talk track per step, cheapest-wow-first, ≤4 LLM calls, "if it breaks in the room" pivots a 429/open-circuit into the ops story. Completes the FDE embed trilogy (demo / runbook / cost model) |
| `SECURITY.md` | 📝 Security answers | The customer security-questionnaire answer sheet (§3-14 Walk 71): data-flow/PII, auth posture, prompt-injection + model-output-trust (earned citations, human gate, blast radius), MCP boundary, secrets, audit — every row cites shipped code/tests, plus the honest "what we do NOT do" list |
| `PILOT.md` | 📝 Pilot report | "Did it work?" answered with numbers (§3-14 Walk 80, the embed family's seventh page — this one renews): day-1 criteria each tied to a shipped endpoint, 4 value stories, week-1 tasks (golden set, manual baseline, build stamp), and the honest what-4-weeks-can't-prove section |
| `SLO.md` | 📝 SLA sheet | "What do we sign?" (§3-14 Walk 66, the embed quartet's fifth page): SLIs defined from shipped surfaces, per-surface-class targets, refusals-budgeted-separately clause, error-budget policy, and the two refusals (no out-promising the supplier, no accuracy SLA — eval-gated process instead) |
| `NARRATION_LAB.html` | 🔨 Showcase HTML | Deep concept HTML — **Narration Lab design (mint/teal)**, distinct from Java-track's Corner Notes |
| `NARRATION_STUDY.html` | 📘 Personal learning | **Rajat's Q&A journal** for the narration track. 6 concept sections (structured output / RAG / retry / rate limiter / correlation IDs / degrade-not-fail) + "Daily interview questions" blocks for P2 Days 2–6 and P3 Days 2–6 (3 Qs per day, per rule 3-11). Teaching-mode Q&A still to come. Narration Lab mint/teal base + amber Q&A accent (parallel to TICKET_STUDY's teal-on-cream) |
| `Dockerfile`, `docker-compose.yml` | Config | Local run — compose runs BOTH halves since P8 D3 (API + worker, shared SQLite bind-mount; in-compose delivery = the sweep, honestly commented in the file) |
| `smoke.sh` | ⚙️ Smoke (P8 D3, walk 38) | Zero-quota, zero-credential wiring check: /health, /stats, 3 auth-gated routes MUST 401, /docs. Run after any `compose up` or against any deployment (`BASE_URL=...`). Live-verified GREEN |
| `P8_DEPLOY.md` | 📝 Go-live runsheet (P8 D4, walk 40) | **Rajat's ordered checklist of every live/cloud leg**: quota-only evals + chaos + MCP drill → SQS leg → Week-4 stack (budget guard + teardown) → P7 AWS half (honestly DESIGN-ONLY) → parking list. Each step points at its existing doc; fail-closed eval gates between phases |
| `pyproject.toml`, `uv.lock` | Config | Python deps (uv-managed) |
| `src/narration_enrichment/**` | Code | main.py, service.py, config.py, models.py, db.py, rag.py, rate_limiter.py, correlation.py, schemas.py + P2: chunker.py, policy_ingest.py, s3_store.py + P3: auth.py, chat_service.py + P4: job_queue.py, worker.py (second entry point: `python -m narration_enrichment.worker`) + P5: tools.py (whitelisted read-only tool registry) + P6: dispute_agent.py, dispute_judge.py + P5.5: circuit_breaker.py, load_shed.py + P7: bm25.py, telemetry.py, model_router.py + §3H: mcp_server.py (MCP JSON-RPC server) + §3-12/§3-14 self-walks: semantic_cache.py (near-identical response cache, `/ops/cache`), pii.py (regex PII redaction guardrail on /enrich), insights.py (recurring-payee / subscription signal `GET /insights/recurring` + stopped-charge churn alert `GET /insights/stopped` — pure read, GROUP BY in DB), retrieval_eval.py (recall@k + MRR harness, code-graded; runner `eval/run_eval_retrieval.py` + `eval/golden_retrieval.json`), token_bucket.py (per-key MCP call budget — burst/sustain token bucket on POST /mcp), merchant_norm.py (canonical merchant key + display name — unites "Swiggy"/"SWIGGY Ltd" in insights), faithfulness.py (model-graded answer-vs-context judge — counts from the judge, score in code; calibration runner `eval/run_eval_faithfulness.py` + `eval/golden_faithfulness.json`), shadow.py (walk 121 — shadow-mode model evaluation: candidate model auditions on live /enrich traffic post-response, zero user exposure; `shadow_runs` table + `GET /ops/shadow` rollup), prompt_registry.py (walk 122 — content-derived prompt versions stamped on every llm_calls row; `/ops/llm.active_prompts`), drift.py (walk 123 — PSI prediction-drift monitor over the category distribution; `GET /ops/drift`), quantization.py (walk 131 — binary/int8 embedding quantization + two-stage rescore, pure Python, unwired by design; bench `eval/run_bench_quantization.py` FREE) + 3 dayN scratch scripts kept as historical record |
| `scripts/create_api_key.py` | Code | CLI-only API-key mint (P3 Day 2) — prints raw key once, stores only the sha256 hash |
| `tests/**` | Tests | 556 tests, pytest (LLM + embedding boundaries mocked, real DB via in-memory SQLite + StaticPool, SQS via moto; `conftest.py` sets a placeholder GEMINI_API_KEY + resets the breaker/shed shared state so a fresh clone runs order-independent with no `.env`; `test_chaos.py` = combined-failure invariants; P6's dispute suites incl. the AST human-gate tripwire) |
| `eval/**` | Eval | 17-example golden dataset + policy_seeds.json + run_eval.py; P6: golden_disputes.json (8 cases incl. a required injection case) + run_eval_disputes.py (LLM-as-judge + fail-closed threshold gate) — run_bench_quantization.py (walk 131) + run_eval_retrieval.py default mode are FREE; the rest cost real API quota, run manually; persist eval_runs/eval_results since P3 Day 5 |
| `narration_enrichment.db` | Runtime | SQLite persistence (gitignored) |

### ☕ Original Java baseline (`backend/`)

UFC/betting Spring Boot backend. Reference architecture. Treated as largely complete.

| File | Purpose |
|---|---|
| `LEARNING_NOTES.md` | Prose revision |
| `CORNER_NOTES.html` | Original Corner Notes design system HTML — the template for `SEAT_LOCK.html` + `SAGA_LAB.html` |
| `HELP.md` | Spring Initializr generated help |
| `src/**` | Java code (Spring Boot 3, JPA, MySQL, Flyway, DTOs, optimistic locking) |
| `pom.xml`, `mvnw*` | Maven build |

---

## 4. The 3 HTML design systems — which is which

| Design system | Colors | Used in | Vibe |
|---|---|---|---|
| **Corner Notes** | Cream `#F5F1E8` bg, amber `#A9761F` accent | `CORNER_NOTES.html`, `SEAT_LOCK.html`, `SAGA_LAB.html` | Warm, notebook, boxing/UFC |
| **Narration Lab** | Mint `#EDF1F2` bg, teal `#0E8B8D` accent | `NARRATION_LAB.html` | Cool, scientific, lab-notebook |
| **Ticket Study** | Corner Notes cream base + teal Q&A accent | `TICKET_STUDY.html` | Hybrid — same as Corner Notes but Q&A blocks visually distinct via teal borders |
| **Narration Study** | Narration Lab mint/teal base + amber Q&A accent | `NARRATION_STUDY.html` | Hybrid — same as Narration Lab but Q&A blocks visually distinct via amber borders |

**Deliberate:** Java tracks use Corner Notes for visual continuity. Python track uses Narration Lab so at a glance you can tell which track you're viewing. Each track's `*_STUDY.html` uses that track's base palette + the *contrasting* accent for Q&A blocks — teal-on-cream for ticketing, amber-on-mint for narration — so a fresh reader can tell "explained content" from "questions asked" at a glance in either track.

---

## 5. File relationships — who references whom

### Bootstrap chain (a new session's reading path)
```
FILE_GUIDE.md → AGENTS.md → track ROADMAP → track README (build log) → track LAB HTML (deep concepts)
                          → NEXT_PATH.md (for cross-track view)
```

### Learning arc chain (active teaching)
```
TICKET_STUDY.html sections/Q&A ← taught from ← SEAT_LOCK / SAGA_LAB ← code in inventory-service / booking-service
LEARNING_NOTES.md ← prose revision covering the same material
WEEK1_REVIEW.md / WEEK2_DESIGN.md ← interview Qs to be answered independently
```

### Docs referenced from AGENTS.md §8 (key files map)
AGENTS.md is the single source of truth for what files matter for the current work; it points to every file listed in this guide.

### Ticketing service dependency
```
booking-service (Week 2)  ─── HTTP ───►  inventory-service (Week 1)
    │                                        │
    ▼                                        ▼
  Postgres (booking DB)              Postgres (inventory DB) + Redis
   [same Postgres server, two databases via db-init/]
```

### Design system origin
```
backend/CORNER_NOTES.html (original)
        │
        ├──► ticketing-platform/SEAT_LOCK.html    (copied styling, Week 1)
        ├──► ticketing-platform/SAGA_LAB.html     (copied styling, Week 2)
        ├──► ticketing-platform/PAYMENT_LAB.html  (copied styling, Week 3)
        ├──► ticketing-platform/WEEK4_CLOUD.html  (copied styling, Week 4 + inline-SVG diagrams)
        ├──► ticketing-platform/ARCHITECTURE.html (copied styling, cross-week evolution overview)
        └──► ticketing-platform/TICKET_STUDY.html (copied styling + teal Q&A extension)

narration-enrichment/NARRATION_LAB.html (separate, mint/teal design system)
        │
        └──► narration-enrichment/NARRATION_STUDY.html (copied styling + amber Q&A extension)
```

---

## 6. Legend / conventions

| Symbol / term | Meaning |
|---|---|
| 🤖 Bootstrap | Meta-doc for AI agents / fresh readers |
| 🗺️ Plan | Forward-looking (what should happen) |
| 📖 Build log | Backward-looking (what did happen) |
| 🔨 Showcase | Deep-concept HTML for portfolio / others |
| 📘 Personal | Rajat's own learning / revision |
| 📝 Design/Interview | Spec + unanswered Qs |
| 📜 Historical | Frozen; superseded but kept for reference |
| ⚙️ Config | Deployment / runtime |

**Terminology:**
- "Track" = a parallel project stream. Repo has 3 tracks: Java baseline (`backend/`), GenAI Python (`narration-enrichment/`), Ticketing microservices (`ticketing-platform/`).
- "Phase" = ticketing roadmap unit (Phase 0 → Phase 8+). See `ticketing-platform/ROADMAP.md`.
- "Project" = GenAI roadmap unit (P1 → P8). See `Jarvis_GenAI_Path.md`.
- "Showcase" vs "Study" HTMLs — showcase is for others to read; study is Rajat's personal Q&A companion.

---

## 7. State that lives OUTSIDE this repo — pointers

Some information intentionally does NOT live in a repo file:

| State | Where it lives | Why not in repo |
|---|---|---|
| **Local memory files** | `~/.claude/projects/C--Users-Lenovo-Downloads-mmstuff-dev-codes-Practice-java-GenAiBackend/memory/` on this machine | Machine-bound, not portable. Duplicated in structure by `AGENTS.md` for the portable version |
| **Recent git history** | `git log` | Duplicating history in a file drifts. Use `git log --oneline` |
| **Currently-running processes** | OS process table + Docker daemon | Ephemeral by nature |
| **User's interview answers** | Rajat writes them directly in `WEEK1_REVIEW.md` / `WEEK2_DESIGN.md` when ready | By design — writing is the learning |
| **JUnit tests for Resilience4j behavior** | Not yet written (deferred per user directive to end-of-Week-2 clean pass) | Explicit deferral, see AGENTS.md §3 rule 8 |
| **The `.env` file** (real, with actual creds) | Local only, gitignored | Secrets |

---

## 8. Discovery patterns — "how do I find X"

| I need… | Read this file |
|---|---|
| The rules of engagement | `AGENTS.md` §3 (Standing rules) |
| Current work state | `AGENTS.md` §4 (Current state) |
| What's next on the ticketing track | `ticketing-platform/ROADMAP.md` |
| What's next on the GenAI track (strategy) | `Jarvis_GenAI_Path.md` |
| What's next on the GenAI track (execution + P2 day plan) | `narration-enrichment/ROADMAP.md` |
| Combined next steps | `NEXT_PATH.md` |
| Deep understanding of Week 1 (ticketing) | `ticketing-platform/SEAT_LOCK.html` |
| Deep understanding of Week 2 (ticketing) | `ticketing-platform/SAGA_LAB.html` |
| Deep understanding of Week 3 (ticketing) | `ticketing-platform/PAYMENT_LAB.html` |
| Deep understanding of narration P1 | `narration-enrichment/NARRATION_LAB.html` |
| Design paper for narration P2 (next work unit) | `narration-enrichment/P2_DESIGN.md` |
| Rajat's active learning progress (ticketing) | `ticketing-platform/TICKET_STUDY.html` + `AGENTS.md` §5 |
| Rajat's active learning progress (narration) | `narration-enrichment/NARRATION_STUDY.html` (scaffolded, empty until teaching-mode begins here) |
| Interview questions to answer | `ticketing-platform/WEEK1_REVIEW.md` + `WEEK2_DESIGN.md` + `WEEK3_DESIGN.md` + `narration-enrichment/P2_DESIGN.md` §10 |
| Code for the booking flow | `ticketing-platform/booking-service/src/**` |
| Code for the seat/hold logic | `ticketing-platform/inventory-service/src/**` |
| How to run everything locally | `ticketing-platform/README.md` "Run locally" section |
| Endpoint contracts | Each `*-service/README.md` |
| A specific bug's story | `SAGA_LAB.html` Bug Museum (B1-B6) or `SEAT_LOCK.html` |
| Resilience4j gotchas | Local memory `resilience4j_bug_museum.md`, or `SAGA_LAB.html` §B5 §B6 |
| Docker patterns on this machine | Local memory `docker_local_dev_patterns.md`, or `AGENTS.md` §7 |

---

## 9. Update discipline — how to keep THIS file current

**When adding a new file**, add a row to §3 (Complete file map) in the appropriate track. State the category, purpose, and (if relevant) size.

**When adding a new design system** (unlikely — three is enough), add a row to §4.

**When adding a new track** (very unlikely), add its subsection to §3 with the standard layout.

**When the reading order should change** (e.g. a new critical file is added), update §1.

**Categories in §2 rarely change** — they're a stable mental model. Only add a new category if a genuinely new kind of file appears.

**Trigger:** any new file added at the repo root, or any new top-level file in a track (`ticketing-platform/`, `narration-enrichment/`, `backend/`). Config/code files inside `src/**` don't need a new row here — they're covered by the "each service directory has standard Maven/Python layout" pattern.

---

## 10. What this file is NOT

- ❌ Not a build guide — see each track's `README.md`
- ❌ Not a rulebook — see `AGENTS.md`
- ❌ Not a roadmap — see `ROADMAP.md` / `Jarvis_GenAI_Path.md` / `NEXT_PATH.md`
- ❌ Not a tutorial — see `LEARNING_NOTES.md` per track or `TICKET_STUDY.html`
- ❌ Not a status report — see git log + `AGENTS.md` §4

It is **only** a map. A "you-are-here" board.

---

## 11. One-paragraph summary (for a very fast reader)

> This repo hosts three parallel engineering-learning tracks in one place. **`backend/`** is a Java Spring Boot baseline (UFC/betting, largely complete). **`narration-enrichment/`** is Python + FastAPI + Gemini + Instructor + RAG (P1 done through Week 4). **`ticketing-platform/`** is a Java microservices track building a District/BookMyShow-style booking system — Week 1 (inventory-service) done, Week 2 (booking-service saga) done through Day 4 including live-verify. Every track has: a **`README.md`** (build log), a **`LEARNING_NOTES.md`** (prose revision), and a **deep concept HTML** (`SEAT_LOCK.html` / `SAGA_LAB.html` for ticketing, `NARRATION_LAB.html` for narration, `CORNER_NOTES.html` for backend). The ticketing track additionally has **`ROADMAP.md`** (master plan), **`WEEK1_REVIEW.md`** and **`WEEK2_DESIGN.md`** (interview questions), and **`TICKET_STUDY.html`** (Rajat's personal Q&A journal, distinct from showcase). Repo-root **`AGENTS.md`** is the portable bootstrap for AI agents (rules + current state); **`NEXT_PATH.md`** is the cross-track forward plan; **`Jarvis_GenAI_Path.md`** is the GenAI roadmap. Standing rules: no `Co-Authored-By` trailer on commits, ask before push, subdirs never separate repos, learning-first over test-first.

That paragraph, plus this file's tables, gives a new agent everything.

---

*File is maintained alongside `AGENTS.md`. If in doubt about a file's purpose, this map is the answer. If the answer is not here, add it.*
