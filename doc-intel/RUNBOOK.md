# RUNBOOK — doc-intel (the 3am one-pager)

**Who reads this:** whoever gets asked "why is this invoice stuck?" or "can we trust these
numbers?". **Ground rule:** every document carries its own custody record — a named status,
a recorded parse route, per-field evidence, and a review audit trail. Step 1 is reading that
record (`show`), not re-running the pipeline. Every check is a copy-paste command; this file
lives in git next to the code.

All commands run from `doc-intel/`. Everything below is FREE except `extract` (☁️ priced).

## First 3 minutes

```bash
uv run docintel list              # 1. all documents, newest first — statuses at a glance
uv run docintel show <id>         # 2. THE record: status, parse_route, failure_reason, fields + evidence
uv run docintel report -o review.html   # 3. the whole review queue on one page (open in a browser)
```

## Symptom → check → action

| # | Symptom | Check (shipped) | Action |
|---|---|---|---|
| 1 | Document "stuck" | `show <id>` — the status IS the position in the pipeline | RECEIVED → run `parse <id>`; PARSED → `extract <id>` (☁️); EXTRACTED → `route <id>`; IN_REVIEW → a human's turn (`report`). Nothing moves by itself — read-only v1 has no background workers. |
| 2 | `PARSE_FAILED` with reason `NoTextLayer` | `show <id>` | It's a scan — the text-layer rung honestly refused instead of returning silent empty. The OCR rung is NAMED, not built (honesty ledger). Get a born-digital copy, re-`parse <id>` (PARSE_FAILED → PARSED is the one legal recovery). |
| 3 | `EXTRACT_FAILED` with a class name ("ValidationError") | `show <id>` | Provider reply was junk/refused — class-name-only by design (provider text is untrusted). Check GEMINI_API_KEY / DOCINTEL_MODEL, then re-run `extract <id>` (☁️; EXTRACT_FAILED → EXTRACTED is the only exit). ZERO rows were written on failure — no cleanup needed. |
| 4 | A field is flagged `fabricated_evidence` | `show <id>` — the field's flag + capped confidence | The model quoted "evidence" that is NOT in the document. CODE dropped the fake quote and capped confidence at 0.5, so the row routed to review — the blast radius is already contained. A spike across documents = the model drifted: check DOCINTEL_MODEL, consider re-running the EvalOps gates locally. |
| 5 | EVERYTHING lands IN_REVIEW | `report` — read `review_reasons` per doc (they are named: `below_floor:total:0.6<0.8`, `rule:…`) | If one field's floor dominates, the floor may be mis-set for this corpus — but floors are GOLDEN-PROVEN: change the floor and its golden together or CI blocks (that's the point). If `rule:totals_mismatch` dominates, the documents really do have broken arithmetic. |
| 6 | Auto-approve rate flat / review queue never shrinks | `report` header rate + `candidates` | The improvement loop runs on humans: corrections mine golden candidates (`candidates` lists them). An empty candidates list + a full queue = reviewers approving without correcting — the loop is dead at the human step, not in code. |
| 7 | Reviewer corrected a field but old evidence still shows somewhere | `show <id>` | Correction sets confidence 1.0, flags `human_corrected`, and CLEARS old evidence ("a stale reason never lies" applies to evidence too). If you still see a quote, you're reading a stale `report` file — re-run `report`. |
| 8 | Same file ingested twice | `ingest <paths>` output says NEW vs DUP | Identity is the content CHECKSUM — same bytes land on the same row, filename is metadata. A DUP is the dedup working, not data loss. |
| 9 | CI gate FAIL (`evalops gate`) | Gate output names the golden case | Routing/evidence contract drifted. Fix the code, or change floor + golden TOGETHER with the decision recorded — never loosen to get green. |
| 10 | "Can I trust this value?" | `show <id>` — the field's verbatim evidence + `parse_route` | Evidence is CODE-verified containment in the parsed text (model proposes, code decides); `parse_route` says how the text itself was obtained. Both printed on one screen — that's the provenance answer. |

## What this system will NOT do (don't hunt ghosts)

- **Confidence is NOT a calibrated probability** — floors are tuned on goldens from THIS
  corpus; never quote "0.9 confident" to a customer as if it were math.
- **No OCR / no VLM parsing yet** — scans fail NAMED (row 2). Paid rungs are [Rajat] decisions.
- **No bounding boxes** — provenance is text-span (verbatim quote), not pixels.
- **No multi-reviewer web app** — static HTML + CLI; the trigger is ≥2 concurrent reviewers.
- **Missing evidence is never punished** — only FABRICATED evidence is (asymmetric by design:
  punishing absence teaches the model to always invent a quote).
- **Terminal states are sticky** — AUTO_APPROVED/APPROVED/REJECTED never reopen; re-ingest a
  corrected source file instead (new bytes = new checksum = new row).

## Escalation packet

`show <id>` output + the `report` HTML + `candidates` + the gate name if CI is red. The
document row, its fields, and the review audit trail are the complete custody record.
