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

## Run it

```bash
cd doc-intel
uv sync
uv run pytest -q            # 14 tests, zero network
uv run docintel ingest path/to/file.pdf   # FREE: checksum-idempotent, row = RECEIVED
uv run docintel list                      # FREE
uv run docintel show 1                    # FREE: status + route + fields
```

DB = `docintel.db` (sqlite) or `DOCINTEL_DATABASE_URL` / `--db`. Parse/extract stages land
in P2–P3; nothing priced exists yet.
