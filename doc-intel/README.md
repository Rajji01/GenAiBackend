# doc-intel — Document Intelligence Pipeline (GOAL P-V)

Dirty real-world documents (statements/invoices/KYC PDFs) → parse ladder → **schema-first
extraction with per-field evidence + confidence** → per-field routing (floors + rule
validators) → **human review queue** whose corrections become eval goldens → downstream
analytics. The last of the five GOAL.md projects; the enterprise-FDE workload.

Design: `P-V_DESIGN.md` (10 frozen decisions, Dec-2026 research-grounded).
Notes: `DOCINTEL_LAB.html` (rose palette — Hinglish cards + diagrams + interview Qs).

## Why this exists (the researched gap)

Vendors sell the extractor. What production actually needs — the custody ladder, verbatim
evidence verified in code, floors calibrated on YOUR corpus (confidence is not a probability),
rule validators beside confidence, and the correction→golden feedback loop — is "left to the
implementer." That gap is this project.

## Build log

- **Walk 169 (2026-12-31) — P0 design freeze.** `P-V_DESIGN.md`: parse LADDER with recorded
  route (born-digital text-layer free rung default; OCR = honest seam; VLM = priced [Rajat]
  leg), per-field `{value, evidence, confidence}` with code-verified verbatim evidence
  (merchant_evidence at document scale), router = floors + recomputed-rule validators into ONE
  review queue, EvalOps customer #4 (floors proven by golden gates), correction→candidate
  mining loop + tracked auto-approve rate, static-HTML+CLI review surface (escaped), read-only
  v1. Honesty ledger: no paid OCR, no bounding boxes, no multi-reviewer web app (trigger named).

- **Walk 170 (2026-12-31) — P1 trail store + status machine (14/14 first-run).** Own uv
  project. `db.py`: documents / document_blobs (raw bytes = the replay lever) /
  extracted_fields (UNIQUE per doc+name, upsert replaces) / review_actions (audit:
  who/when/before/after). Checksum-idempotent ingest (same bytes = same row whatever the
  filename). Named-transition status machine — `advance()` is the only door; illegal moves
  raise naming the legal targets; PARSE_FAILED/EXTRACT_FAILED each have exactly one exit
  (back through their stage); terminal states sticky + DB CHECK constraints. CLI stub
  (`docintel ingest/show/list`). Day-1 CI `ci-doc-intel.yml` (zero secrets, zero network).

- **Walk 171 (2026-12-31) — P2 parse ladder rung 1 (23/23, 9 new first-run).** `parse.py`:
  cheapest-first `(route, fn)` ladder; success records `parse_route` on the document ("how was
  this text obtained" = the first post-mortem question); all-rungs-fail = PARSE_FAILED with the
  last failure's CLASS NAME only. Rung 1 shipped (pypdf text-layer + strict-UTF-8 txt); OCR/VLM
  = named seams (a same-signature callable appends to the ladder — fake-OCR test proves it).
  Honesty pins: scan-twin PDF (opens fine, no text) → NoTextLayer, never a silent empty;
  binary garbage → strict UnicodeDecodeError, never laundered via errors="replace"; oversized
  text truncated WITH a visible mark. Fixtures GENERATED in-test (`make_pdf` computes xref
  offsets itself; `make_pdf(None)` = the scan twin). CLI gains `docintel parse <id>` (FREE).

- **Walk 172 (2026-12-31) — P3 schema-first extractor + evidence lie-detector (35/35, 12 new
  first-run).** `extract.py`: extractor = a seam (`(parsed_text, field_names) -> raw JSON`),
  no provider SDK ever imported. The model only PROPOSES `{name, value, evidence, confidence}`;
  CODE decides: verbatim-in-text quote → verified; **fabricated quote → dropped + confidence
  capped 0.5 + flagged** (0.98→0.5 pinned); missing quote → logged, never punished (asymmetric
  punishment); un-asked field names dropped (no minted surface); confidence clamped to [0,1]
  as untrusted input; junk JSON / schema violation / extractor crash → EXTRACT_FAILED with
  class name only (SECRET-leak test) + zero rows + open retry lane.

- **Walk 173 (2026-12-31) — P4 router (46/46, 11 new first-run).** `router.py`: pure code,
  zero model. AUTO_APPROVED only when every required field exists with a floor-clearing
  confidence, nothing is flagged, and every rule validator passes; otherwise IN_REVIEW with
  the EXACT named failure list stored (`documents.review_reasons` JSON). Pins: confidence
  None can't clear any floor; a fabricated-evidence row reviews even above its floor (flag
  beats number); `totals_rule` RECOMPUTES arithmetic (an arithmetic error ships with 0.99
  confidence precisely because the model never did the arithmetic); unparseable values are
  the floors' problem, not the rule's; non-required fields never block.

- **Walk 174 (2026-12-31) — P5 review loop + escaped static report (57/57, 11 new first-run).**
  `review.py` (approve/correct/reject, IN_REVIEW only — the status machine refuses everything
  else) + `report.py` (self-contained HTML, stdlib, no server) + CLI verbs. The correction is
  the product: it fixes the field (confidence 1.0, `human_corrected` flag, OLD evidence
  cleared — the quote justified the old value) AND queues a golden candidate (input =
  parsed_text, expected = the human's value; re-correction updates it — latest human word
  wins). Every verb writes an audit row. Report shows evidence IN CONTEXT (±60-char excerpt),
  escapes hostile content (`<script>` pinned), and tracks the auto-approve rate with an
  honest empty-denominator state.

- **Walk 175 (2026-12-31) — P6 EvalOps customer #4 (2× GATE: PASS live, CI-wired).**
  `eval/evalops/` bridge (fresh in-memory pipeline per case) + routing-contract goldens (6:
  clean→auto_approved; below-floor / missing / no-confidence / flagged / rule-mismatch →
  named review kinds — **changing a floor without moving the golden gate is now CI-blocking**)
  + evidence-contract goldens (4: verify / fabricate-cap 0.98→0.5 / never-punish-missing).
  `ci-doc-intel.yml` runs both gates and now watches `evalops/**` (path-dep re-prove rule).
  EvalOps now has FOUR dogfood customers.

- **Walk 176 (2026-12-31) — P7 live Gemini extractor + runsheet — P-V CODE-SIDE COMPLETE 🏁
  (63/63).** `live_extractor.py`: lazy `google.genai` import (zero-network paths never touch
  the SDK — pinned via `sys.modules`), parsed document data-framed with closing-marker
  neutralization (a hostile document can't instruct its own extractor), "prefer null over
  guessing" in the prompt AND the schema. The live reply goes through the SAME
  `extract_document()` lie-detector as fixtures — this module adds transport, not trust.
  CLI: `extract` (PRICED) + `route` (FREE). With this, ALL FIVE GOAL projects are code-side
  complete.
- **Walk 181 (2026-12-31) — `RUNBOOK.md`: the 3am one-pager** (GOAL §6 DoD item-5 gap closed).
  10 symptom→check→action rows, every check a CLI-verified shipped verb. Step 1 = `show <id>`
  (each document carries its own custody record: status + parse_route + evidence + audit) —
  not a pipeline re-run. Review-queue overflow answered without floor-lowering (floors are
  golden-proven; floor + golden change together or CI blocks); will-NOT-do list kills the
  ghost hunts ("confidence ≠ probability", NAMED scan failures, asymmetric evidence rule).

## [Rajat] P7 live drill (the one priced leg)

```bash
cd doc-intel
# GEMINI_API_KEY env me set karo (ya narration-enrichment/.env se nikal ke)
uv run docintel ingest path/to/real-statement.pdf
uv run docintel parse 1                   # scan ho to PARSE_FAILED (honest) - born-digital lo
uv run docintel extract 1 --fields vendor,total,date   # ☁️ PRICED: 1 LLM call
uv run docintel route 1 --spec vendor:0.7 --spec total:0.8
uv run docintel report -o review.html     # browser me kholo
# low-confidence/flagged fields dikhe to:
uv run docintel review correct 1 total <sahi value>    # golden candidate mine hota hai
uv run docintel candidates
```

## Run it

```bash
cd doc-intel
uv sync
uv run pytest -q            # 57 tests, zero network
uv run docintel ingest path/to/file.pdf   # FREE: checksum-idempotent, row = RECEIVED
uv run docintel parse 1                   # FREE: text-layer ladder; exit 1 = PARSE_FAILED
uv run docintel list                      # FREE
uv run docintel show 1                    # FREE: status + route + fields
uv run docintel report -o review.html     # FREE: review queue + auto-approve rate (escaped HTML)
uv run docintel review correct 1 total 165.00   # FREE: fixes field + queues a golden candidate
uv run docintel review approve 1          # FREE: IN_REVIEW -> APPROVED (audited)
uv run docintel candidates                # FREE: mined goldens from corrections
```

DB = `docintel.db` (sqlite) or `DOCINTEL_DATABASE_URL` / `--db`. Extract/route run through
the library today (fixture extractor in tests); the LIVE Gemini extractor + its CLI wiring is
P7 ([Rajat]). Nothing priced exists yet.
