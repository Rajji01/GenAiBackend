# P-V Design — Document Intelligence Pipeline (`doc-intel/`)

**Phase 0 design freeze — walk 169 (2026-12-31).** GOAL.md P-V: dirty real-world documents →
parse → structured extraction **with per-field evidence + confidence** → human-review queue for
low-confidence rows → downstream analytics. The last of the five GOAL projects; the
"enterprise FDE workload" (healthcare/fintech paperwork is where enterprises actually bleed).

House pattern: new arcs start with a design paper. This one freezes the decisions so later
walks implement, not re-litigate.

---

## §0 What the ecosystem says (research, Dec 2026)

1. **The parse stage dominates, and it's a ladder, not a box.** Production write-ups agree the
   OCR/parse step — not the LLM — dominates end-to-end latency and cost, and the right parse
   path depends on the document: a digitally-born PDF has a text layer (free, exact), a scan
   needs OCR, and layout-heavy documents reward a vision model. NVIDIA's guidance names this
   explicitly (PDFium for born-digital, OCR for balance, VLM parser when structure drives
   quality); an arXiv production paper (2605.18818) found OCR dominating latency in their
   K8s + message-queue deployment.
2. **Provenance is the product.** Azure's architecture guidance: keep layout/bounding
   boxes/reading order early and make every later step traceable; "any extraction pipeline
   that cannot guarantee quality, reliability and provenance introduces long-term operational
   risk." Practitioner consensus: schema-first extraction, every field carries a citation and
   a validation result.
3. **HITL routing is per-FIELD, and confidence alone is not enough.** Google Document AI /
   AWS / vendor guides converge: thresholds are per field type; documents with missing key
   fields route to review; **rule checks (totals arithmetic, date sanity, format checks) join
   the same queue** because confidence misses whole error classes; reviewers need the source
   + values + scores on one page; the audit trail (raw output, reviewer, timestamp,
   correction) feeds a ground-truth store; **track the auto-approve rate — a flat rate means
   the feedback loop is dead**.
4. **Confidence scores are not calibrated probabilities.** Every serious guide says tune
   thresholds on your own data, not vendor defaults. That is an eval problem — and we own an
   eval platform.

The gap that is OUR product (same move as P-III): vendors sell the extractor; the custody
ladder, the evidence discipline, the calibrated routing and the correction→golden loop are
"left to the implementer." We build exactly that, provider-thin.

## §1 Frozen decisions (10)

1. **Own uv project `doc-intel/`** (per-project copy rule; `cd doc-intel && uv run pytest`).
   Day-1 CI `ci-doc-intel.yml`, zero secrets, zero network.
2. **Document row = truth; the pipeline is P4's custody ladder at document scale.**
   `documents` table with a named-transition status machine
   (RECEIVED → PARSED → EXTRACTED → {AUTO_APPROVED | IN_REVIEW} → {APPROVED | REJECTED};
   PARSE_FAILED / EXTRACT_FAILED are states, not exceptions). Ingest idempotent by content
   checksum (same bytes twice = same row). Raw bytes stored separately from derived text
   (raw store = the replay lever: re-parse/re-extract without re-upload).
3. **Parse ladder, cheapest-first, honesty-flagged:**
   rung 1 = **text-layer extraction for born-digital PDFs (pypdf, free, default)**;
   rung 2 = **scanned-OCR named-not-built** (Tesseract = an optional local install — a paid
   API would break the free-tier rule; the seam exists, the rung is honest);
   rung 3 = **VLM parse (free-tier Gemini vision) — priced, [Rajat]'s live leg**.
   Which rung ran is RECORDED on the document (`parse_route`) — "how was this text obtained"
   is the first post-mortem question. A PDF with no text layer and no OCR available =
   PARSE_FAILED with a named reason, never a silent empty extraction.
4. **Schema-first extraction with per-field evidence — merchant_evidence at document scale.**
   Every extracted field is `{value, evidence, confidence}` where `evidence` is a VERBATIM
   substring of the parsed text. CODE verifies the quote (case-insensitive containment);
   fabricated evidence → value kept but confidence CAPPED + flagged (walk-136's asymmetric
   punishment: missing evidence is logged never punished, fake evidence is punished).
   Field schemas `extra="forbid"`, nullable-with-semantics (null = "not present", never a
   sentinel string that would poison downstream GROUP BYs).
5. **Routing = per-field floors + rule validators, same queue.** A document auto-approves
   only when every REQUIRED field clears its floor AND every rule validator passes
   (totals arithmetic recomputed in code, date sanity, format checks). Any failure → ONE
   review row naming exactly which fields/rules failed. Rules catch what confidence misses;
   both land in the same reviewer surface.
6. **Thresholds are calibrated, not guessed — EvalOps customer #4.** Field floors live in
   config with the vendor-default disclaimer encoded: goldens (labeled documents) +
   `evalops gate` prove the floors on OUR corpus in CI; changing a floor without moving the
   golden gate is CI-blocking. Confidence-is-not-probability is a design input, not a
   footnote.
7. **The correction loop is the product (evalops mining, document edition).** Reviewer
   approves/corrects per field; every CORRECTION is a candidate golden (input = parsed text,
   expected = the human's value) promotable into the dataset the gate runs on. Audit row for
   every review action (who/when/before/after). **Auto-approve rate is a tracked ops number**
   — flat rate = dead loop (research finding #3, made a surface).
8. **Review surface = static HTML + CLI, no dashboard server** (evalops report posture).
   `docintel report` renders the queue (document text excerpt around each evidence span +
   value + confidence + failed rules on one page — the reviewer-experience finding);
   `docintel review approve/correct/reject` = the CLI verbs. All DB strings escaped
   (walk-149 stored-XSS lesson: hostile document content IS the queue's data).
9. **Zero-network, zero-LLM test suite.** Fixture parsers + fixture extractor behind
   Protocols (the P-III seam pattern); real pypdf parsing tested on tiny committed fixture
   PDFs (generated, no third-party content). Live Gemini extraction = [Rajat]'s leg at P7
   with runsheet commands.
10. **Read-only v1.** The pipeline never writes anywhere but its own DB; downstream
    "analytics" = one read endpoint/CLI over APPROVED rows. No upload UI (CLI ingest of
    local files); web upload = designed-and-deferred with the same valve/auth posture P4
    proved.

## §2 Architecture

```
 local files (pdf/txt)
        |
   docintel ingest  --checksum-idempotent--> documents row (RECEIVED, raw bytes stored)
        |
   parse ladder (route recorded):
     text-layer (pypdf, free) -> [OCR seam: named] -> [VLM: Gemini vision, priced]
        |                                   PARSE_FAILED = a state w/ reason
   parsed_text stored (derived, rebuildable)
        |
   extractor (schema-first LLM; fixture in tests):
     fields = {value, evidence, confidence}  -- evidence CODE-verified verbatim
        |
   router (pure code): per-field floors + rule validators
        |                        |
   AUTO_APPROVED            IN_REVIEW --> docintel report (static HTML)
        |                        |         docintel review approve/correct/reject
        |                   corrections -> candidate goldens (EvalOps customer #4)
        v
   APPROVED rows -> analytics read surface + auto-approve-rate ops number
```

## §3 Phases

| Phase | Ships | Proof |
|---|---|---|
| P0 | this paper + LAB + state sync | — |
| P1 | uv project, documents/fields/review tables, checksum ingest, status machine, day-1 CI | tests first-run green |
| P2 | parse ladder rung 1 (pypdf) + route recording + PARSE_FAILED honesty + fixture PDFs | parse tests, zero network |
| P3 | schema-first extractor seam + evidence verification + confidence cap | fabricated-evidence drill |
| P4 | router (floors + rule validators) + review queue rows | all-failure-classes pinned |
| P5 | review CLI + static HTML report (escaped) + audit rows + correction→candidate | round-trip drill |
| P6 | EvalOps customer #4: goldens + gates in CI; auto-approve-rate surface | GATE: PASS live |
| P7 | live legs runsheet: Gemini extraction + (optional) VLM parse + real statement drill | [Rajat] |

## §4 Honesty ledger (said now, so demos never oversell)

- **No paid OCR, no Tesseract bundled** — rung 2 is a seam + install note, not shipped code.
- **Not a browser-grade review UI** — static HTML + CLI; a multi-reviewer web app
  (locking, assignment) is named with its trigger (≥2 concurrent reviewers).
- **No bounding boxes** — evidence is text-span provenance, not pixel provenance; pixel-level
  highlighting needs layout-aware parsing (the VLM rung's future).
- **Confidence comes from the model and is treated as UNTRUSTED** — routing trusts floors
  proven by goldens, never the number alone.

## §5 [Claude] / [Rajat] boundary

[Claude]: everything in P0–P6 (code, fixtures, CI, gates, report, notes).
[Rajat]: P7 live drills (GEMINI_API_KEY runs on a real statement PDF), any real OCR install,
any decision to expose an upload surface.
