# P8_DEPLOY.md — Rajat's go-live runsheet (P8 D4, §3-14 walk 40)

**What this is:** every live/cloud leg that has accumulated across the arcs, in ONE
ordered checklist — cheapest and most-local first, each step pointing at the detailed
doc that already exists (this file duplicates nothing, §3-7). Everything here is
**[Rajat]-owned by standing rule** (§3-2 real AWS, §3-6 live quota); Claude pairs on
reading plans and verifying results. Tick boxes as legs complete; this file is the
arc's audit trail.

**Ordering rationale (read once):** quota-only legs before AWS legs (no teardown, no
bill, instant rollback = close the terminal); within AWS, the ₹-cheapest stack first
(two SQS queues ≈ free tier) before the big one (RDS Multi-AZ + NAT + ALB + Fargate —
the meter runs while it exists). Nothing below depends on a step above it failing to
matter: each phase has its own "green = proceed" gate.

---

## Phase 0 — prerequisites (one-time, ~10 min)

- [ ] `git pull` + CI green on the current HEAD (badges on the root README — the
      correctness gate has run on every push since 2026-11-14).
- [ ] **`GEMINI_API_KEY` reachable by the app** — in the OS env or uncommented in
      `narration-enrichment/.env`. (Walk-38 live catch: it's commented out there —
      the API won't boot without it.)
- [ ] Tools present: `aws --version`, `terraform -version`, `docker`, `psql`.
      (Neither binary exists on the authoring machine — honest flag, both infra
      READMEs say the same.)
- [ ] `aws sts get-caller-identity` → the intended account. Region: `ap-south-1`.

## Phase 1 — quota-only legs (no AWS, no teardown; stop anytime)

Run from `narration-enrichment/`, API up (`uv run uvicorn narration_enrichment.main:app`
or `GIT_SHA=$(git rev-parse --short HEAD) docker compose up` — the stamp makes
`GET /ops/version` answer with THIS checkout, walk 79/85), worker up for the async checks. **Each run costs real Gemini
quota — free-tier is ~5/min, 20/day on generation: do these on separate days or on a
paid key.** Every runner exits 1 below its threshold (fail-closed) — a red exit is a
finding, not a crash.

- [ ] **1a. Enrichment eval** — `uv run python eval/run_eval.py` (17 cases ≈ 17 calls).
      Gate: pass-rate ≥ threshold → proceed.
- [ ] **1b. Dispute agent eval** — `uv run python eval/run_eval_disputes.py` (8 cases,
      multi-call per case — the priciest runner; LLM-as-judge + injection case).
- [ ] **1c. Retrieval, all channels** — `uv run python eval/run_eval_retrieval.py
      --channels all` (1 live embed/case ×5; the free BM25 half ran in CI-era tests).
      This closes P7's "live recall@k hybrid-vs-dense" leg with real numbers.
- [ ] **1d. Faithfulness judge CALIBRATION** — `uv run python eval/run_eval_faithfulness.py`
      (5 labeled cases). Read the judge-vs-label agreement — the judge gates nothing
      until this number is seen (walk-10 rule).
- [ ] **1e. Chaos drill on real Gemini** — `PROD_HARDENING.md` §6: pull the network /
      exhaust quota mid-batch and watch breaker-open → 503+Retry-After → recovery
      order. Pairs with `RUNBOOK.md` rows 1–3.
- [ ] **1f. MCP live client drill** — `pip install mcp`, wrap `mcp_server.handle_message`
      in FastMCP/stdio (MCP_DESIGN.md §5 sketch), connect Claude Desktop or Cursor,
      run one `tools/list` + one hostile `tools/call` (expect the audited refusal).
      Closes the MCP arc's deployment leg.

**Gate:** 1a–1d green (or their failures understood and logged in eval_runs) before
any AWS money — evals are the "is it worth deploying" answer.

## Phase 2 — narration SQS (the ₹-cheapest AWS leg, ~30 min)

Doc: **`infra/README.md`** (this directory) — follow it verbatim.

- [ ] `terraform init → validate → plan → apply` in `narration-enrichment/infra/`
      (two queues + one redrive policy — read the plan, it should be exactly 3 things).
- [ ] Outputs → `.env` (`INGEST_QUEUE_URL`, `INGEST_DLQ_URL`), restart API + worker —
      zero code changes (`job_queue.get_queue()` switches on the env var).
- [ ] The **kill-the-worker failure experiment** (infra/README §Live verification):
      Ctrl-C mid-PROCESSING → visibility timeout → restart → redelivery DROPPED by
      the CAS. At-least-once proven live.
- [ ] Teardown when done playing: `terraform destroy` (queues are free-tier-friendly,
      but a clean account is a clean account).

## Phase 3 — ticketing Week-4 stack (the big one; the meter runs)

Doc: **`ticketing-platform/infra/terraform/README.md`** — its §Apply-flow is the
7-step sequence (state bucket → init → validate/plan [Claude reads the plan] →
build+push x86 images → apply → create the two DBs → `verify.sh`). Nothing to
repeat here; two additions:

- [ ] Budget guard BEFORE apply: RDS Multi-AZ + NAT + ALB + 2 Fargate tasks ≈ the
      most expensive thing this repo ever creates — set an AWS Budget alert first.
- [ ] After `verify.sh` green: run the task-crash failure experiment from
      `WEEK4_DESIGN.md` (stop a task → ALB health-check replaces it) — Week 4's
      Day-5 promise, finally live.
- [ ] **Teardown the same day** unless actively using it (`terraform destroy`;
      snapshots are off by design — Week-4 infra is disposable).

## Phase 4 — P7's AWS half (pgvector / Secrets / API GW / ECS for narration)

**Honest status: DESIGN ONLY — no Terraform exists for this yet** (P7_DESIGN named
it as the AWS half; it was never authored). Decision for Rajat: (a) skip until the
platform has a real user, (b) ask for a walk to author it (it would reuse Phase-3's
VPC/SG/IAM shapes + add RDS-pgvector and Secrets-Manager-instead-of-.env). Do NOT
treat this phase as blocked-on-Rajat work that exists — it's un-started by choice (§3-7).

## Also open, not deploy-shaped (parking list)

Spring AI port (own greenlight) · a second real vendor key for the P7 fallback chain ·
live SKIP-LOCKED cross-replica check on real Postgres · WEEK3/WEEK4 interview answers
(writing is the learning) · full local stack + React TicketDesk e2e drill.

---

**The one-line contract of this file:** when every box above is ticked, nothing in
this repo is "authored but never run" — the honesty ledger closes.
