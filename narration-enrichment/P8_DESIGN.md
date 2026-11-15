# P8 — Capstone: assembly, CI/CD, and the delivery story (design paper)

**Day 1 deliverable — §3-14 walk 36 (2026-11-14).** Same contract as P2–P7's papers:
decisions + why, before code. The master plan says P8 = "full stack, CI/CD, end-to-end
system design" — this paper pins what that means for THIS repo, and what deliberately
stays Rajat's.

---

## 1. What P8 is — and what it is NOT

**P8 is not a feature arc.** P1–P7 + the hardening/MCP/self-walk arcs already built the
platform: enrichment, policy RAG, chat, async pipeline, tools, agentic disputes, judges,
multi-model routing, MCP, caches, insights — **468 tests** of it. Building "one more
feature" for a capstone would be résumé theater.

**P8 is the delivery arc.** The honest gap audit (§2) shows what a real team would call
missing: nothing gates a commit, there is no one-command full-stack run, and the cloud
half is designed but not assembled. The capstone closes the gap between "code that works
on the author's machine" and "a system someone else can pull, verify, run, and deploy."

> Interview framing: *"my capstone wasn't a new model feature — it was making the
> platform SHIPPABLE: a test gate on every commit, a reproducible full-stack run, and a
> deploy story with an honest boundary between what CI proves and what evals prove."*

## 2. The gap audit (what exists vs what P8 adds)

| Layer | Already shipped | P8 closes |
|---|---|---|
| Features | P1–P7 + walks: all surfaces | — (nothing new) |
| Tests | 468 narration + 128 ticketing, zero-Docker by design | **nothing RUNS them automatically** |
| Local run | Dockerfile + compose (API only) | compose doesn't run the **worker**; no one-command full stack |
| Evals | 5 harnesses (enrich/disputes/retrieval/faithfulness/policy) | not wired to any gate — and deliberately stay quota-gated (§4) |
| Cloud | Terraform skeletons (narration `infra/`, ticketing `infra/terraform/`) | assembly + apply = **[Rajat]** (§3-2); P8 documents the deploy sequence |
| Release | git log | CI badge + a versioned "what you get at this commit" README block |

## 3. CI design — GitHub Actions, two jobs, zero secrets

**The walk-29 dividend is the whole design:** the suite needs no API key, no network, no
Docker (conftest placeholders + mocked boundaries + in-memory SQLite + mocked PTM in
Java). So CI needs **zero repository secrets** — the workflow that can't leak a key is
the one that never holds a key. (The course keys live only in the gitignored `.env`;
CI never sees them, by construction.)

- **Job 1 — narration:** `uv sync --locked` (the lockfile IS the contract — a stale lock
  fails here the way it failed the 2026-10-04 fresh clone) → `uv run pytest` (468, ~25s).
- **Job 2 — ticketing (Docker-free slice):** payment `mvnw test` (41) + booking's
  Docker-free subset (`-Dtest='OutboxEventTest,OutboxServiceTest,OutboxPublisherTest,BookingRecoveryServiceTest'`, 16)
  + inventory/notification `mvnw test-compile` (their suites are Testcontainers-gated —
  CI says so honestly instead of pretending they ran).
- **Path filters:** narration job skips when only `ticketing-platform/**` changed and
  vice versa — a docs-only commit runs neither. Walk/notes commits stay cheap.
- **Caching:** uv cache + `~/.m2` keyed on lockfiles. Cold ~6–8 min, warm ~2–3.
- **Trigger:** `push` + `pull_request` on `main`. First real run happens on Rajat's next
  push (push stays his word, §3-2) — the workflow file itself is testable locally only
  by YAML/structure checks, flagged honestly.

## 4. The line CI must not cross: tests gate commits, evals gate releases

The GenAI-specific design decision. The 468 tests are **deterministic** — mocked LLM,
pinned behavior, they can block a merge. The 5 eval harnesses are **probabilistic and
priced** — they burn Gemini quota, their pass-rate moves with the provider, and a judge
needs calibration before it gates anyone (walk 10's rule). Putting evals in the commit
gate would make CI flaky, slow, secret-holding, and quota-bankrupt within a week.

So: **CI = the correctness gate (free, deterministic, every commit). Evals = the quality
gate (quota'd, threshold-checked via `run_eval_*`'s exit-1 contract, run deliberately —
before a release or a prompt/model change, on Rajat's trigger per §3-6).** The eval
runners already fail-closed with exit codes, so wiring them into a `workflow_dispatch`
(manual) CI stage later needs only a secret — deliberately deferred, not forgotten.

## 5. One-command full stack (the "someone else's machine" test)

`docker compose up` today runs the API alone. P8 adds the **worker** service (same
image, `command: python -m narration_enrichment.worker`) so the async pipeline actually
drains in a compose run, plus a `smoke.sh`: health → key-less 401 proof → one mocked-off
enrich… no — **smoke uses only the free surfaces** (health, /stats, auth posture,
insights on an empty DB) so it costs zero quota and still proves the stack is wired.
Ticketing keeps its §7 pattern (Postgres+Redis in Docker, services on host) — compose
unification across tracks is explicitly NOT a goal (two stacks, two run stories, §3-7).

## 6. The [Claude]/[Rajat] boundary for P8

| Work | Owner |
|---|---|
| Workflow YAML, compose changes, smoke script, docs | **[Claude]** — authored + structure-verified locally |
| First green CI run (needs a push) | **[Rajat]** — push is his word |
| GitHub settings (branch protection, badge visible) | **[Rajat]** |
| Terraform apply / ECS / RDS / Secrets / API GW | **[Rajat]** (§3-2) — P8 only writes the deploy-sequence doc |
| Live eval runs behind `workflow_dispatch` + a repo secret | **[Rajat]** (§3-6) |

## 7. Day plan

- **D1 (this paper)** — design + ROADMAP §3I. ✅ walk 36
- **D2** — `.github/workflows/ci.yml` (both jobs + path filters + caches) + README badges
  + the honest "what CI proves / what it can't" README block.
- **D3** — compose: worker service + healthcheck ordering + `smoke.sh` (free surfaces
  only) + a README "run the whole thing" section.
- **D4** — deploy-sequence doc (`P8_DEPLOY.md`): the exact [Rajat] click-path from
  `terraform apply` to a green `verify.sh`, both tracks, with the P7 AWS-half open legs
  folded in. No new Terraform unless a gap blocks the sequence.
- **D5** — closeout: LAB/STUDY/ROADMAP/AGENTS/CHAIN sync + the capstone interview story
  (one paragraph, rehearsable).

## 8. The capstone story (D5 — the one paragraph to rehearse cold)

> *"My capstone wasn't another model feature — the platform already existed: enrichment,
> policy RAG, grounded chat, an async pipeline, tool-calling, an agentic dispute workflow
> with a structural human gate, hybrid retrieval, model routing, MCP — 468 deterministic
> tests around it. The capstone made it SHIPPABLE. I drew one line that drives everything:
> **deterministic tests gate commits, priced evals gate releases** — so CI runs the whole
> suite on every push with ZERO repository secrets (the suite was built to need no key, no
> network, no Docker — so the pipeline that can't leak a credential is the one that never
> holds one; it went green on its first real run), while the five eval harnesses stay
> deliberate, threshold-checked and fail-closed, because a judge gates nobody until it's
> calibrated. Then I closed the 'works on my machine' gap: one `docker compose up` runs
> both halves of the async pipeline, a zero-quota smoke script proves any deployment is
> wired — including asserting that auth survived the deploy, because a 200 on a gated
> route is a worse incident than a 500 — and a go-live runsheet orders every remaining
> live leg cheapest-first with an eval gate before any cloud spend. The honest boundary
> is part of the design: what's authored-and-verified vs what runs on the customer's
> trigger is written down, not blurred."*

Fallback one-liner if time is short: **"the capstone is the delivery arc — CI with zero
secrets gating commits, calibrated evals gating releases, and a runsheet that leaves
nothing authored-but-never-run."**

## 9. Interview Qs (6 — answers are the learning, Rajat writes them)

1. Your test suite mocks the LLM. What exactly is CI proving, then — and what would a
   green CI + a terrible product look like? (Hint: contract vs quality; §4's line.)
2. Why is "zero secrets in CI" a design achievement here rather than a limitation?
   Trace WHICH prior decisions made it possible (conftest placeholder, mocked
   boundaries, in-memory DB, kill-switch default).
3. The eval harnesses exit 1 below threshold. Why NOT run them on every PR anyway,
   with a small golden set? Name all three costs (flake, latency, quota) and the
   calibration argument (walk 10).
4. A fresh clone's `uv sync --locked` fails in CI but the author's machine is green.
   What class of bug is this, where did this repo actually hit it, and why does CI
   catch it structurally?
5. Testcontainers suites don't run in this CI. Defend reporting "compiled, not run"
   over (a) spinning Docker-in-CI and (b) silently skipping. When does the answer flip?
6. Why does the compose worker share the API image instead of its own Dockerfile?
   When would you split them? (Hint: same deps today; split when scaling/runtime
   profiles diverge — §3-7 until then.)
