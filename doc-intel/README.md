# doc-intel â€” Document Intelligence Pipeline (GOAL P-V)

Dirty real-world documents (statements/invoices/KYC PDFs) â†’ parse ladder â†’ **schema-first
extraction with per-field evidence + confidence** â†’ per-field routing (floors + rule
validators) â†’ **human review queue** whose corrections become eval goldens â†’ downstream
analytics. The last of the five GOAL.md projects; the enterprise-FDE workload.

Design: `P-V_DESIGN.md` (10 frozen decisions, Dec-2026 research-grounded).
Notes: `DOCINTEL_LAB.html` (rose palette â€” Hinglish cards + diagrams + interview Qs).

## Why this exists (the researched gap)

Vendors sell the extractor. What production actually needs â€” the custody ladder, verbatim
evidence verified in code, floors calibrated on YOUR corpus (confidence is not a probability),
rule validators beside confidence, and the correctionâ†’golden feedback loop â€” is "left to the
implementer." That gap is this project.

## Build log

- **Walk 169 (2026-12-31) â€” P0 design freeze.** `P-V_DESIGN.md`: parse LADDER with recorded
  route (born-digital text-layer free rung default; OCR = honest seam; VLM = priced [Rajat]
  leg), per-field `{value, evidence, confidence}` with code-verified verbatim evidence
  (merchant_evidence at document scale), router = floors + recomputed-rule validators into ONE
  review queue, EvalOps customer #4 (floors proven by golden gates), correctionâ†’candidate
  mining loop + tracked auto-approve rate, static-HTML+CLI review surface (escaped), read-only
  v1. Honesty ledger: no paid OCR, no bounding boxes, no multi-reviewer web app (trigger named).

- **Walk 170 (2026-12-31) â€” P1 trail store + status machine (14/14 first-run).** Own uv
  project. `db.py`: documents / document_blobs (raw bytes = the replay lever) /
  extracted_fields (UNIQUE per doc+name, upsert replaces) / review_actions (audit:
  who/when/before/after). Checksum-idempotent ingest (same bytes = same row whatever the
  filename). Named-transition status machine â€” `advance()` is the only door; illegal moves
  raise naming the legal targets; PARSE_FAILED/EXTRACT_FAILED each have exactly one exit
  (back through their stage); terminal states sticky + DB CHECK constraints. CLI stub
  (`docintel ingest/show/list`). Day-1 CI `ci-doc-intel.yml` (zero secrets, zero network).

- **Walk 171 (2026-12-31) â€” P2 parse ladder rung 1 (23/23, 9 new first-run).** `parse.py`:
  cheapest-first `(route, fn)` ladder; success records `parse_route` on the document ("how was
  this text obtained" = the first post-mortem question); all-rungs-fail = PARSE_FAILED with the
  last failure's CLASS NAME only. Rung 1 shipped (pypdf text-layer + strict-UTF-8 txt); OCR/VLM
  = named seams (a same-signature callable appends to the ladder â€” fake-OCR test proves it).
  Honesty pins: scan-twin PDF (opens fine, no text) â†’ NoTextLayer, never a silent empty;
  binary garbage â†’ strict UnicodeDecodeError, never laundered via errors="replace"; oversized
  text truncated WITH a visible mark. Fixtures GENERATED in-test (`make_pdf` computes xref
  offsets itself; `make_pdf(None)` = the scan twin). CLI gains `docintel parse <id>` (FREE).

- **Walk 172 (2026-12-31) â€” P3 schema-first extractor + evidence lie-detector (35/35, 12 new
  first-run).** `extract.py`: extractor = a seam (`(parsed_text, field_names) -> raw JSON`),
  no provider SDK ever imported. The model only PROPOSES `{name, value, evidence, confidence}`;
  CODE decides: verbatim-in-text quote â†’ verified; **fabricated quote â†’ dropped + confidence
  capped 0.5 + flagged** (0.98â†’0.5 pinned); missing quote â†’ logged, never punished (asymmetric
  punishment); un-asked field names dropped (no minted surface); confidence clamped to [0,1]
  as untrusted input; junk JSON / schema violation / extractor crash â†’ EXTRACT_FAILED with
  class name only (SECRET-leak test) + zero rows + open retry lane.

## Run it

```bash
cd doc-intel
uv sync
uv run pytest -q            # 35 tests, zero network
uv run docintel ingest path/to/file.pdf   # FREE: checksum-idempotent, row = RECEIVED
uv run docintel parse 1                   # FREE: text-layer ladder; exit 1 = PARSE_FAILED
uv run docintel list                      # FREE
uv run docintel show 1                    # FREE: status + route + fields
```

DB = `docintel.db` (sqlite) or `DOCINTEL_DATABASE_URL` / `--db`. Extract stage lands in P3;
nothing priced exists yet.
