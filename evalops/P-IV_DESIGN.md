# P-IV_DESIGN.md — EvalOps Phase 0: the design freeze

> **Status:** FROZEN 2026-12-02 (walk 140). Blueprint = `BLUEPRINT.md` (the why / market / wedges).
> This paper = the WHAT, pinned down so Phase 1+ code never re-litigates it.
> House pattern: every new arc starts with a design paper (§3-15 / GOAL.md §4).

---

## 0. One-liner

**EvalOps** — the eval platform that closes the loop: production failures become eval cases,
judges are calibrated before they grade anyone, and releases are **blocked by evidence**
(`evalops gate`, fail-closed). Open-source shape, self-host-first, `pip install` → SQLite → Postgres.

Positioning sentence (frozen): *"Langfuse watches, Braintrust experiments — EvalOps GATES."*

## 1. What Phase 1 ships (and what it deliberately does not)

Phase 1 = the **core engine**: "promptfoo with a database."

| In Phase 1 | Deliberately NOT in Phase 1 (named trigger) |
|---|---|
| Dataset registry — JSON file → versioned, checksummed rows | UI (P6 — engine before pixels) |
| Code-graded scorers (pure Python, zero deps) | LLM judges (P3 — need the calibration machinery first) |
| Runner — task × cases × scorers → persisted run + per-case results | OTel ingest / candidate mining (P4 — the loop needs a registry to promote INTO) |
| `evalops gate` — fail-closed thresholds + per-case floors, exit 1 | Pairwise/bootstrap stats (P5 — gate on means first, significance second) |
| CLI: `register / run / gate / history` | GitHub Action wrapper (P2 close — it's 20 lines over the CLI) |
| SQLite default, `EVALOPS_DATABASE_URL` → Postgres | Multi-tenant auth (server arc; the library runs local-first) |

## 2. Frozen decisions (the ones code must obey)

1. **Pure metrics core.** `metrics.py` imports stdlib only. A scorer is
   `(output_text, case) -> Score{value: 0..1, passed, reason}`. The metrics ARE the product —
   no LangChain/LiteLLM/provider SDK anywhere in core. The task under test is just a Python
   callable; EvalOps never makes an LLM call in Phase 1.
2. **Dataset identity = content checksum** (P2-narration's idempotent-by-checksum, reused).
   Register the same JSON twice → same version, zero new rows. Edit one case → NEW version,
   old runs keep pointing at the exact cases they ran. Version history is how eval-set decay
   becomes visible later.
3. **Every case carries provenance**: `authored` | `mined`. Phase 1 only writes `authored`,
   but the column exists from day 1 — the close-the-loop wedge (mined-from-prod cases) lands
   in a schema that already expects it. Additive-nullable-first (LLD Card 22).
4. **A run is an immutable record.** Run row = (dataset_version, task name, scorer list,
   timestamps, summary JSON). Result row per case = (output, per-scorer scores, passed,
   latency_ms, error). **An exploding case is a RESULT, not a crash** — error class recorded,
   passed=False, run continues (degrade-not-fail; one poison case never kills the suite run).
5. **Gate semantics are fail-closed, frozen now even though gate ships in walk 142:**
   - threshold names a metric that doesn't exist in the run → **FAIL** (a typo must never pass a release);
   - any errored case → counts as a floor breach (an eval that crashed proves nothing);
   - per-case floor: one case below floor fails the gate even if the MEAN clears it
     (walk-10's rule: a 0.25 hallucinated case can't hide inside a 0.81 mean);
   - breach → exit code 1. CI reads exit codes, not prose.
6. **Storage = SQLAlchemy, SQLite file by default** (`evalops.db`), `EVALOPS_DATABASE_URL`
   env flips to Postgres with zero code change. Schema evolution = additive `_ensure_column`
   style until the server arc earns Alembic (named trigger, not now — §3-7).
7. **Task seam = `module:function`.** CLI imports it; SDK takes any callable. The platform
   stays provider-agnostic by construction — the customer's task holds their SDK, not ours.
8. **Notes discipline (Rajat, 2026-12-02): every P-IV walk ships its card in
   `EVALOPS_LAB.html`** — Hinglish-easy, with a real diagram/flow/table, written so Rajat
   can READ and understand without opening the code. Interview Qs live in the LAB too
   (one file for this project — §3-7, no separate STUDY until the LAB outgrows).

## 3. Data model v1 (Phase 1 tables)

```
datasets   id PK · name · version INT · checksum sha256 · created_at
           UNIQUE(name, checksum)  ← re-register same content = same row
cases      id PK · dataset_id FK · case_key (unique per dataset) · input_json
           expected_json · provenance CHECK('authored','mined') · meta_json
runs       id PK · dataset_id FK · task_name · scorers_json · started_at
           finished_at · summary_json
results    id PK · run_id FK · case_id FK · output_json · scores_json
           passed BOOL · latency_ms · error (nullable — class name only)
```

Later phases ADD tables (gates, judges+calibration, traces, candidates) — they never reshape
these four. That promise is what makes Phase 1 shippable.

## 4. The run pipeline (the flow every surface shares)

```
dataset.json ──register──▶ datasets+cases (checksum: same content = same version)
                               │
evalops run ──────────────▶ runner: for each case ─▶ task(input) ─▶ [scorers]
                               │                        │ error? → result(error, passed=F)
                               │                        ▼
                               └──────────────▶ results rows + run row (summary)
                                                        │
evalops gate ◀── thresholds.json ──────────────▶ verdict: PASS / FAIL (exit 0/1)
```

## 5. CLI contract (frozen names)

| Command | Does | Exit |
|---|---|---|
| `evalops register <file.json>` | checksum-idempotent dataset registration | 0 |
| `evalops run <file.json> --task pkg.mod:fn --scorer exact [...]` | register + run + print per-case table + run id | 0 (run errors are DATA) |
| `evalops gate --config gate.json` | run + judge thresholds, fail-closed | **0 pass / 1 breach** |
| `evalops history [--limit N]` | recent runs, newest first | 0 |

## 6. Dogfood plan (P-I = first customer)

Phase 2 close: narration-enrichment's golden sets re-expressed as EvalOps datasets, its CI
gaining an `evalops gate` step. The 556-test platform becomes the case study — same discipline
the blueprint promised ("the gate IS the pitch").

## 7. Interview Qs (design-paper six)

1. **Why is the metrics core dependency-free?** Because the product IS the grading — a
   framework dep makes us a plugin of someone else's roadmap, and customers must be able to
   vendor one file. (Wedge 5: run-anywhere.)
2. **Why checksum-versioned datasets instead of mutable ones?** A run must forever point at
   the EXACT cases it graded — mutable datasets make historical scores unfalsifiable; and
   silent edits are how eval-set decay hides.
3. **Why is an errored case a result row and not an exception?** One poison case killing a
   500-case suite = no evidence at all; recorded-and-failed = evidence plus a work item.
   Same asymmetry as the narration batch door.
4. **Why fail-closed on an unknown threshold name?** A typo'd gate that silently passes is
   worse than no gate — the gate's entire value is that red means stop; fail-open gates
   train people to ignore red.
5. **Why per-case floors when you already gate the mean?** Means launder catastrophes —
   one fabricated answer in a compliance flow is a lawsuit, not a rounding error.
6. **Why provenance on day 1 with only one value?** Schema is incentive design — the
   close-the-loop wedge needs `mined` to be a first-class citizen, not a retrofit; additive
   columns are cheap now and political later.
