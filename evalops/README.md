# EvalOps (P-IV) — evals that gate releases

> *"Langfuse watches, Braintrust experiments — EvalOps GATES."*

The eval platform that closes the loop: production failures become eval cases, judges are
calibrated before they grade, and releases are **blocked by evidence** — `evalops gate`,
fail-closed, exit 1 in CI.

| Read | What |
|---|---|
| `BLUEPRINT.md` | Market research, competitors, the five wedges, phases P0–P7 |
| `EVALOPS_BLUEPRINT.html` | The visual pitch (4 diagrams) — open in a browser |
| `P-IV_DESIGN.md` | Phase 0 design freeze: data model, gate semantics, CLI contract |
| `EVALOPS_LAB.html` | **Build notes per walk** — easy cards, flow diagrams, tables, interview Qs |
| `PUBLISH.md` | Phase 7 runsheet — the PyPI publish checklist ([Rajat]'s boxes) |

## Operating it — the runbook (walk 196)

CI red on a gate? Judge said CANNOT GATE? **`RUNBOOK.md`** is the one-pager: 10
symptom→check→action rows where every check is a shipped command — and the headline
rule: most “incidents” here are the fail-closed contract firing correctly. Read it
before lowering any floor.

## Quickstart (zero LLM calls, zero credentials)

```bash
cd evalops
uv sync
uv run pytest -q                          # 60 passed
uv run evalops run examples/smoke_dataset.json --task examples/demo_task.py:classify
uv run evalops gate --config examples/gate.json   # exit 0 = release allowed
uv run evalops history
```

## GitHub Action (one step in any workflow)

```yaml
- uses: ./evalops            # external repos: Rajji01/GenAiBackend/evalops@main (post-publish)
  with:
    config: eval/evalops/gate_pii.json
    working-directory: narration-enrichment
    evalops-path: ../evalops # monorepo mode; omit after the PyPI publish
```

## Build log

- **Walk 140 (2026-12-02)** — Phase 0 design freeze (`P-IV_DESIGN.md`): 8 frozen decisions
  (pure metrics core, checksum-versioned datasets, error-is-a-result, fail-closed gate,
  provenance from day 1, SQLite→Postgres via env, module:function task seam, LAB notes
  discipline).
- **Walk 141 (2026-12-02)** — Phase 1 core engine SHIPPED: `metrics.py` (stdlib-only scorers:
  exact/contains/icontains/regex) · `schemas.py` (extra=forbid dataset contracts, dup-key
  validation) · `db.py` (4 tables, StaticPool in-memory fix pre-applied) · `datasets.py`
  (checksum-idempotent registry, edits bump version) · `runner.py` (exploding case = result
  row, errored stays in every denominator, min_score None-never-fake-0.0) · `gate.py`
  (fail-closed: unknown metric FAILs, errored case breaches even without a floor, per-case
  floor catches what the mean hides) · `cli.py` (register/run/gate/history, gate speaks exit
  codes). **17/17 tests green first run; CLI live-drilled** — passing gate exit 0, typo'd
  metric → "GATE: FAIL (release blocked)" exit 1, history shows 3 runs all on dataset v1
  (checksum idempotency observed live).

- **Walk 142 (2026-12-02)** — Phase 2 dogfood STARTED: **the narration platform (P-I) is now
  gated by EvalOps in its own CI.** `narration-enrichment/eval/evalops/` = bridge (stdlib-pure
  tasks: `pii_task`, `merchant_task`) + 2 golden datasets (expected values DERIVED from shipped
  behavior, not guessed — incl. the honest `[REDACTED_CARD]AMAZON PAY` trailing-space pin) +
  2 gate configs (pass_rate 1.0, per_case_floor 1.0). `ci-narration.yml` gained 2 gate steps
  (`uv run --project ../evalops` — zero install coupling, zero secrets, zero LLM calls) and
  watches `evalops/**` (engine change must re-prove the gates it powers). New `ci-evalops.yml`:
  17 tests + dogfood #0 (EvalOps gates itself on the smoke example). **Live-drilled:** both
  real gates PASS exit 0; a scratch regression sim → "GATE: FAIL (release blocked)" exit 1
  with a readable expected-vs-got reason.

- **Walk 143 (2026-12-02)** — Phase 2 CLOSED: **composite GitHub Action** (`action.yml` —
  gate as one workflow step; monorepo mode via `evalops-path`, PyPI mode fails loudly until
  the Phase 7 publish: a gate that cannot run must FAIL, not pass) + **third golden: lexical
  retrieval** (shipped BM25's tokenizer/idf-floor/ranking pinned on a fixed mini-corpus,
  4 cases live-derived; gibberish-query tie-break deliberately NOT pinned — arbitrary
  semantics don't belong in a golden). Narration CI's third gate runs VIA the Action (its own
  dogfood); the two direct-CLI gates stay as the proven baseline. Action YAML-parsed;
  authored ≠ executed — first green run lands on the next push.

- **Walk 144 (2026-12-02)** — Phase 3 STARTED with its structural half: `calibration.py`
  (stdlib-only) — `agreement()` (rate + Cohen's kappa + confusion quadrants; kappa None on
  degenerate distributions, never faked) and `can_gate()` — **the product rule as code: a
  judge with <30 human labels or <0.85 agreement cannot gate anyone**; refusal reasons name
  the dangerous fp quadrant. Known kappa value (κ=0.4) pinned in tests. Suite 17 → **24/24**.
  The LLM judge itself comes next — the cage before the animal.

- **Walk 145 (2026-12-02)** — Phase 3: **judge seam + calibration runs + CLI.**
  `judge.py` — a judge is a plain callable `judge(input, output) -> bool` loaded through
  the same `module:function` seam tasks use (**EvalOps never imports a provider SDK**);
  `run_calibration` executes it over human-labeled examples (`{input, output, human}`,
  extra=forbid) — exploding labels and non-bool returns (`"yes"` would be silently truthy
  = fake data) are recorded and excluded, never counted as agree OR disagree; and
  `calibration_verdict` is fail-closed on top of `can_gate`: ANY judge error refuses
  outright. New `judge_calibrations` table (additive) stores every run — **refusals
  included, they are the audit trail**. CLI: `evalops judge calibrate labels.json
  --judge mod:fn --name X` (exit 1 = CANNOT GATE) + `evalops judge list`. Suite 24 →
  **34/34**. **Live-drilled:** demo judge on 6 labels → agreement 1.000, κ=1.000, and
  still `JUDGE: CANNOT GATE - only 6 labeled examples; calibration needs >= 30`, exit 1 —
  a perfect score on thin evidence opens nothing. That refusal IS the product.

- **Walk 146 (2026-12-02)** — **the judge enters the gate — behind calibration only.**
  Runner: `--judge mod:fn --judge-name X` adds an optional judge scorer (`judge:<name>`
  score per case, in the means, under the floor; judge explosion / non-bool = errored
  case). **Scoring is observation — any judge may score any run.** Gating is power:
  a gate config's `"judge": {name, spec}` makes `evalops gate` look up that judge's
  **LATEST stored calibration first** — missing or CANNOT-GATE → `GATE: FAIL` exit 1
  **before the task runs** (resolve-before-spend; test proves the task never executed),
  and a judge that LOST calibration later loses gating power with it (latest wins,
  test-pinned). Suite 34 → **40/40**. **Live drill, full loop:** uncalibrated gate FAIL →
  thin calibrate CANNOT GATE → gate FAIL again → 35-label calibrate CAN GATE → gate runs
  `mean.judge:demo-judge=1.000` check → **GATE: PASS exit 0**; `judge list` shows the
  2-refusals-then-pass audit trail. **Live catch shipped as a product fix:** PowerShell's
  `Out-File utf8` writes a BOM and `json.loads` crashes on it — all three JSON reads
  (gate config / dataset / labels) now use `utf-8-sig`, BOM'd-file test pinned.

- **Walk 147 (2026-12-02)** — **Phase 4: candidate mining — the closed loop is real.**
  `mining.py` + `candidates` table + CLI: prod failures land in a **review queue**
  (`candidates add`, input-checksum idempotent — the same failure reported twice queues
  once); **automation proposes, a human disposes** — `promote <id> --dataset X --expected
  <json>` turns a candidate into a `provenance="mined"` case in a **NEW dataset version**
  (promotion = edit = new version; old runs stay pinned to their exact cases; the human
  decides expected, prod's answer rides along only as `meta.prod_output` context);
  `reject` keeps the row — "we saw it and said no" is evidence. `evalops export <name>`
  writes a version back to golden-file JSON so it can be committed and gated in CI —
  **round-trip fidelity checksum-PROVEN** (re-registering the export = created False,
  same version; the live drill's gate resolved the exported file to v2 by itself).
  Suite 40 → **48/48**. **Live drill, full loop:** "PAYU rent payment" misclassified in
  prod → queued → promoted (expected `"other"`) → smoke-classifier v2 → export → gate
  runs 5/5 incl. `mined-1` → PASS. Every future release now stands in front of that
  production failure.

- **Walk 148 (2026-12-02)** — **Phase 5: statistical honesty — `evalops compare`.**
  `stats.py` (stdlib-only): **paired** comparison of two runs on the SAME dataset version
  (cross-version compare refused — checksum identity makes "same cases" provable) +
  **bootstrap 95% CI** on the per-case differences (2000 resamples, **seeded = the same
  command prints the same CI**). Verdicts: CI excludes 0 → a winner, by name, with the
  regressed/improved cases listed; CI includes 0 → "noise until proven otherwise";
  **<10 pairs → INSUFFICIENT PAIRS, never a fake call** (the can_gate posture in stats).
  Errored cases excluded from pairing + reported. Suite 48 → **56/56**. **Live drill:**
  a 25%-drop (3/12 regressed) came back CI [−0.50, 0.00] = NOT significant — on 12 cases
  that really is borderline ((9/12)^12 ≈ 3.2%); 6/12 regressed → CI [−0.75, −0.25],
  "A IS BETTER"; same command twice → bit-identical CI. The tool teaches the lesson the
  two-numbers dashboards skip.

- **Walk 149 (2026-12-02)** — **Phase 6, the honest thin UI: `evalops report`.**
  `report.py` — a **self-contained static HTML report** (~3KB, stdlib-only, zero JS,
  dark/light aware) built from the DB: datasets / recent runs (pass_rate colored) /
  **judge calibrations with CAN-GATE verdicts (refusals visible — the audit trail
  rendered)** / pending candidate queue. A CI job uploads it as an artifact; nobody
  operates a dashboard server (that's a different product with a pager). Empty DB renders
  **named empty states** ("no calibrations yet - judges cannot gate" — an empty table that
  teaches the product rule). **Every DB string is html.escape()d** — mined candidates are
  PROD INPUTS, and an unescaped hostile narration in a browser-opened report is stored-XSS
  in eval-tool clothes (test pins a `<script>` dataset name as escaped-never-markup).
  Suite 56 → **60/60**. Live-verified against the day's drill DBs (calibration trail +
  5-run history rendered).

- **Walk 150 (2026-12-02)** — **Phase 7 prep: publish-ready; the publish itself is
  [Rajat]'s** (`PUBLISH.md` runsheet, P8_DEPLOY pattern). LICENSE (MIT) + full pyproject
  metadata (authors/keywords/classifiers/urls) + `evalops --version` (never-crash:
  "unknown" when vendored). **Live finding (PyPI JSON API): the name `evalops` is TAKEN
  (v0.0.6, "TGSC"); `evalops-gate` is available** — the runsheet leads with that naming
  decision. `uv build` run locally: wheel + sdist clean (the build half of
  authored-≠-executed is now EXECUTED; only the upload needs an account). CI: the dogfood
  gate now runs on a file DB, `evalops report` renders THAT run and uploads it as a
  per-push artifact (walk-149's UI dogfooded in its own CI), and `uv build` guards
  packageability on every push. Suite **60/60**.

## What it deliberately does not do yet

No UI, no built-in LLM judge prompts (the judge seam, calibration gate AND gate wiring all
exist — walks 144–146; bring your own judge callable, EvalOps never imports a provider SDK),
no OTel/auto ingest (candidate mining is file/CLI-fed — walk 147; wiring a live failure feed
into `candidates add` is the deployment's job, a named next rung), no live dashboard
(the static report ships the 80% — a server UI's trigger is named: concurrent candidate
review), no server/auth (library-first), not on PyPI yet (Phase 7 — unlocks the Action's
PyPI mode, needs Rajat's PyPI account). Each has a named phase, not a vague "later".
