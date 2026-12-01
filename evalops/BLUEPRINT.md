# EvalOps — Blueprint (P-IV, GOAL.md)

> **Status: BLUEPRINT ONLY — nothing built yet. Rajat decides go/no-go + scope.**
> Visual companion: `evalops/EVALOPS_BLUEPRINT.html` (architecture, the loop, positioning, roadmap — open in a browser).
>
> One-liner: **the eval platform that closes the loop — production failures become eval cases,
> judges are calibrated before they grade anyone, and releases are BLOCKED by evidence, not vibes.**

---

## 0. Why this, why now (the market says it, not us)

Every 2026 hiring/practitioner write-up agrees: tracing, metrics, prompt playgrounds and
annotation queues are **table stakes** — every vendor has them. What practitioners say is still
MISSING (Hamel Husain / Shreya Shankar's eval FAQ, field guides, migration posts):

1. **Nobody auto-generates evals from production.** A 2026 comparison states it flatly: LangSmith, Braintrust and Langfuse ALL require manual eval creation from production observations. Teams re-type their failures into test cases by hand.
2. **Judge calibration is unmeasured.** LLM judges carry systematic bias (verbosity bias etc.); platforms let an uncalibrated judge gate releases with no judge-vs-human agreement number anywhere.
3. **Error analysis / pattern discovery = custom work** — "most tools handle the basics; error analysis usually needs custom work."
4. **The gate is an afterthought.** "The eval system is only useful if it blocks bad changes from shipping" — yet CI gating is a snippet in the docs, not a product surface. Mature teams run TWO tools (a lightweight blocker + a monitoring platform) because no one product does both.
5. **Eval-set decay.** Golden sets go stale/trivial after months of tuning; no product manages rotation from production failures as a first-class flow.
6. **Pricing/self-host pain is pushing teams out:** Braintrust bills per-GB with no cap and no self-host for new customers; LangSmith is per-seat + per-trace; Langfuse (the OSS default) is honest but its EVAL side is weak — slow runs on large datasets, limited run-comparison UI, **no pairwise comparisons, no statistical significance testing**.

**EvalOps = exactly the five missing things, built as the product core, open-source and self-host-first.** We are not building a better tracer — we're building the layer everyone admits is missing ABOVE the tracer.

## 1. Competitors (the real ones) and our wedge

| Competitor | Model | Strength | The weakness we attack |
|---|---|---|---|
| **Langfuse** | OSS (MIT core) + hosted; ClickHouse-acquired | default OSS tracer, OTel-native, huge adoption | eval rigor: slow eval runs, weak run-comparison, no pairwise / no significance testing — teams pair it with Braintrust |
| **LangSmith** | proprietary; per-seat + per-trace | deep LangChain/LangGraph integration | cost at team scale; ecosystem lock-in; manual eval creation |
| **Braintrust** | proprietary; per-GB processed, no spend cap | eval-first UX, experiments/scoring loops | no self-host for new customers; evals don't auto-scale; weak session-level agent monitoring; billing fear |
| **Arize Phoenix / AX** | ELv2 source-available + paid; Dynatrace-acquired | OTel-native tracing + evals | enterprise-APM gravity post-acquisition; eval rigor not the core |
| **W&B Weave / Confident AI (DeepEval) / Promptfoo** | mixed | niche strengths (experiments / metrics lib / CLI checks) | none closes the production→eval loop; promptfoo is pre-prod only |

**Positioning sentence:** *Langfuse watches, Braintrust experiments — EvalOps GATES. Open-source,
runs on your laptop or your VPC, and it's the only one where last week's production failure is
this week's regression test automatically.*

**The five wedges (each maps to something we've already proven in P-I):**
1. **Close-the-loop** — production traces + annotations + gap-mining → *candidate eval cases* queue → one-click promote to a dataset (P-I walk 138's `/ops/gaps` generalized). Attacks gap #1 — the shared weakness of all three leaders.
2. **Calibrated judges as a product rule** — a judge CANNOT gate until its human-agreement number exists and clears a floor; divergence tracked forever; rubrics content-hash versioned (P-I walks 10/122). Nobody else enforces this.
3. **Gate-first** — `evalops gate` CLI + GitHub Action as a PRIMARY surface: fail-closed, per-case floors (a 0.25 hallucinated case can't hide in a 0.81 mean), budget caps, exit codes CI understands (P-I's two-gate rule productized).
4. **Statistical honesty** — pairwise comparisons, bootstrap confidence intervals, significance on run-vs-run deltas ("improved +0.03" without an interval is a vibe); exactly what the OSS leader lacks.
5. **Run-anywhere honesty** — pip install, SQLite single-file start → Postgres at scale; zero mandatory cloud; OTel-compatible ingest so Langfuse/Phoenix users can point existing instrumentation at us. No per-GB fear.

## 2. Product surfaces (what a user touches)

1. **Python SDK** (`evalops` on PyPI): `@evalops.task`, `dataset.run(...)`, scorer registry (code-graded + judge), trace decorator / OTel exporter hookup.
2. **Server** (FastAPI): ingest + datasets + runs + judges + gates + the review queue; auth per key; multi-project.
3. **CLI**: `evalops run`, `evalops gate --dataset golden-v3 --min 0.85 --per-case-floor 0.5`, `evalops judge calibrate`, `evalops diff runA runB`.
4. **CI integration**: a GitHub Action + exit-code contract; release gate ≠ commit gate (priced evals gate releases).
5. **Web UI** (the demo face): run-diff view (side-by-side, pairwise verdicts, significance badge), judge-calibration dashboard (agreement, divergence trend, bias probes), the candidate-case review queue, drift/quality monitors.
6. **Ingest**: native SDK traces + **OTel GenAI semantic-convention ingest** (meet the ecosystem where it already is).

## 3. Architecture (the visual is in BLUEPRINT.html)

```
  your LLM app ──SDK/OTel──▶ INGEST ──▶ traces, costs, outcomes
                                             │
         annotations (👍/👎/labels) ◀── REVIEW QUEUE ◀── auto-mined candidates
                                             │                (failures, abstains,
            promote (one click)              │                 judge-flagged, drift hits)
                                             ▼
                                   DATASET REGISTRY (versioned golden sets,
                                     case provenance: mined vs authored)
                                             │
                                             ▼
                               RUNNERS ── code-graded scorers (exact/recall@k/MRR/
                                             regex/JSON-schema/custom fn)
                                       ── LLM judges (rubric-versioned, CALIBRATION-
                                             GATED: no agreement number → cannot gate)
                                             │
                                             ▼
                      RUN STORE ──▶ diff/pairwise/significance ──▶ GATE (CLI/CI,
                                             │                      fail-closed,
                                             ▼                      per-case floors)
                                   DASHBOARDS + drift + alerts
                                             │
                                             └────────── the loop closes: prod failures
                                                          become next week's gate
```

**Stack (§3-7 — smallest thing that competes):** Python/FastAPI + SQLAlchemy (SQLite→Postgres),
pure-Python metrics core (NO heavy eval-framework dependency — the metrics ARE our product),
provider-agnostic judge client (Gemini free tier first, router seam like P-I), React (Vite) UI
later phases, OTel ingest via the standard JSON/proto endpoint. Everything degrade-not-fail,
everything observable — P-I's disciplines are the house style.

## 4. Data model (first cut)

- `projects` → `api_keys`
- `traces` / `spans` (OTel-shaped: input, output, model, tokens, cost, latency, outcome, session)
- `annotations` (human labels on traces/results: 👍👎, categories, free text)
- `datasets` → `cases` (input, expected/reference, metadata, **provenance**: authored | mined-from-trace-id, created_at) — datasets are VERSIONED (content-hash manifest, P-I's prompt_registry idea on sets)
- `scorers` (code-graded registry) / `judges` (rubric text, rubric_version=sha, model, **calibration runs** → agreement, kappa, bias probes)
- `runs` (dataset_version × app_version × scorer set) → `results` (per-case score, raw output, judge transcript)
- `gates` (dataset, thresholds: mean-min, per-case floor, max-regressions, significance requirement) → `gate_checks` (CI invocations, verdict, evidence link)
- `monitors` (drift/quality rules over production traces) → `alerts`
- `candidates` (the mined queue: trace ref, reason mined, status: pending/promoted/dismissed)

## 5. The six core workflows (each = a demo beat)

1. **Offline regression:** author/import dataset → run scorers → diff vs last run (pairwise + CI badge).
2. **Release gate:** CI calls `evalops gate` → fail-closed verdict with per-case evidence → PR blocked/green.
3. **Judge calibration:** label ~30 cases → judge runs → agreement/kappa + bias probes → judge UNLOCKED for gating only above floor; divergence tracked on every later run.
4. **Production sampling:** OTel/SDK traces in → sampled judge scoring + cost/latency rollups → quality dashboard.
5. **Gap mining (the signature):** failures/abstains/thumbs-down/drift-hits auto-queue as candidates → human promotes → dataset grows from REALITY → eval-set decay solved (rotation report shows set freshness).
6. **Drift + alerting:** output-mix PSI + input centroid z-score (P-I walks 123/133 generalized) + "weak-rate" style monitors with denominators.

## 6. What we already own (the P-I seed — why we can move fast)

| EvalOps piece | Proven in P-I |
|---|---|
| code-graded metrics (recall@k/MRR, rank arithmetic) | `retrieval_eval.py` (walk 7) |
| judge discipline (decompose, code computes score, phantom-quote check, clamps) | `faithfulness.py` (walk 10), dispute judge (P6 D5) |
| calibration-before-gating + divergence logging | walk 10's calibration runner |
| fail-closed gates + per-case floors | `run_eval_*` gates |
| rubric/prompt content-hash versioning | `prompt_registry.py` (walk 122) |
| drift (PSI + self-calibrated centroid z) | `drift.py` (walks 123/133) |
| failure→backlog mining | `/ops/gaps` (walk 138) |
| cost/latency telemetry per call | `telemetry.py` (P7 D3) |
| degrade-not-fail, auth, budgets, runbooks, CI | the whole platform |

Extraction rule: **copy-and-generalize into `evalops/` (own package), don't couple** — P-I stays a
customer OF EvalOps (first dogfood: narration's golden sets run through EvalOps, its CI gate
becomes an EvalOps gate). The dogfood story IS the demo.

## 7. Phasing (walk-sized; each phase ends shippable)

- **Phase 0 — Design freeze (1 walk):** this blueprint → P-IV_DESIGN.md with API/schema finalized + 6 interview Qs (house pattern).
- **Phase 1 — Core engine (3–4 walks):** package skeleton, data model, SDK `run()`, code-graded scorer registry, run store + diff, CLI `run`/`diff`. *Shippable: "promptfoo with a database."*
- **Phase 2 — The gate (2 walks):** `evalops gate` + exit-code contract + GitHub Action + per-case floors + max-regressions; dogfood on P-I's CI. *Shippable: the blocker.*
- **Phase 3 — Judges + calibration (3 walks):** judge registry, rubric versioning, calibration flow + agreement/kappa + bias probes, the cannot-gate-uncalibrated rule. *Shippable: the differentiator.*
- **Phase 4 — Ingest + the loop (3–4 walks):** trace ingest (SDK + OTel), annotations, candidate mining, review queue, promote-to-dataset, decay/rotation report. *Shippable: the wedge nobody has.*
- **Phase 5 — Statistical rigor (2 walks):** pairwise mode, bootstrap CIs, significance on diffs.
- **Phase 6 — UI + polish (3–4 walks):** React dashboard (run-diff, calibration, review queue, monitors), demo script, RUNBOOK/SECURITY/SLO/cost — the GOAL §2 DoD closed.
- **Phase 7 — Compete in public (Rajat's call):** publish to PyPI + GitHub README with the comparison table, dogfood case study ("narration platform gated by EvalOps"), maybe a hosted demo.

~17–20 walks total ≈ 4–5 self-walk sessions.

## 8. Honesty ledger (what we will NOT do, said now)

- **Not an APM.** No infra metrics/log aggregation — OTel ingest for GenAI spans only; Grafana/Datadog keep their job.
- **No prompt playground in v1** (table stakes elsewhere, zero wedge; maybe Phase 7+).
- **No fine-tuning loops.** We measure; we don't train.
- **ClickHouse-scale ingest is a NAMED trigger, not v1** — SQLite/Postgres honest until ~10⁶ traces/day; the migration seam (repository layer) built in from day 1.
- **"Compete" means feature-honest and migration-friendly** (import from Langfuse/promptfoo formats), not marketing-parity on 400 features.

## 9. Risks (named)

- **Crowded market / acquisitions consolidating** (ClickHouse→Langfuse, Dynatrace→Arize): counter = wedge features they structurally under-serve + OSS trust + we need career-grade proof more than market share.
- **Judge-calibration needs labeled data** — the product makes the labeling cheap (30-case flow), and the review queue generates labels as a side effect.
- **UI is where polish dies** — phase-gated to LAST so the engine is real first.
- **Scope creep** — §3-7 + this ledger are the fence; every walk names its phase.

## 10. GOAL §2 DoD mapping

Deploy = compose (server+UI) + `pipx install evalops` | CI = own repo-dir workflows | Evals = it IS the eval system — dogfooded on itself (EvalOps gates EvalOps) + on P-I | Degrade = judge-provider down → code-graded still gate, judges report unavailable-not-zero | Embed family = DEMO/RUNBOOK/SECURITY/SLO/cost + the comparison table | Observability = /metrics + run/gate history | Honesty = §8 | Story = "I built the layer Langfuse users bolt on Braintrust for — and my other platform's CI runs through it."

---
*Sources for the market claims: [Arize eval-platform comparison](https://arize.com/resources/llm-and-agent-evaluation-platforms/), [Hamel Husain — gaps in eval tooling](https://hamel.dev/blog/posts/evals-faq/what-gaps-in-eval-tooling-should-i-be-prepared-to-fill-myself.html), [2026 practitioner field guide](https://dev.to/lamingsrb/llm-evals-in-2026-a-practitioners-field-guide-26if), [LangSmith alternatives / why teams leave](https://www.morphllm.com/comparisons/langsmith-alternatives), [Braintrust alternatives (billing/self-host complaints)](https://www.morphllm.com/comparisons/braintrust-alternatives), [Langfuse practitioner review (eval weaknesses)](https://enterprisedna.co/resources/blog/practitioner-langfuse-review/), [agent-eval gap comparison](https://latitude.so/blog/agent-evaluation-vs-llm-evaluation-traditional-tools-fall-short-2026). Vendor-adjacent sources — pricing/licensing re-verify before any public comparison table.*
