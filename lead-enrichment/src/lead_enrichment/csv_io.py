"""CSV in/out - the free replacement for the reference's Google Sheet.

Same columns as the reference's sample-leads.csv, plus one extension:
`sources` (the code-earned URL list - the sheet never had provenance).

Idempotent re-runs: a row whose status is already "Enriched" is skipped,
so re-running the batch after a mid-run failure costs nothing for the rows
that already succeeded (the 3-layer-idempotency instinct, CSV edition).
Per-row isolation: one lead's failure marks THAT row and the batch continues.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .pipeline import EnrichmentResult
from .schemas import Lead

FIELDNAMES = [
    "company_name", "website", "contact_name", "contact_role", "notes",
    "status", "icp_fit_score", "qualification_tier", "company_summary",
    "recent_news", "talking_points", "outreach_subject", "outreach_email",
    "sources",
]

STATUS_ENRICHED = "Enriched"


@dataclass
class LeadRow:
    lead: Lead
    raw: dict  # the original row, preserved verbatim for passthrough columns


def read_leads(path: str | Path) -> list[LeadRow]:
    rows: list[LeadRow] = []
    with open(path, newline="", encoding="utf-8-sig") as f:  # utf-8-sig: the walk-146 BOM lesson
        for raw in csv.DictReader(f):
            raw = {(k or "").strip(): (v or "").strip() for k, v in raw.items() if k}
            if not raw.get("company_name"):
                continue  # blank/garbage line - skip, never crash the batch
            rows.append(LeadRow(lead=Lead.model_validate(raw), raw=raw))
    return rows


def already_enriched(row: LeadRow) -> bool:
    return row.raw.get("status", "").strip().lower() == STATUS_ENRICHED.lower()


def apply_result(row: LeadRow, result: EnrichmentResult) -> dict:
    e = result.enrichment
    out = dict(row.raw)
    out.update(
        status=STATUS_ENRICHED,
        icp_fit_score=str(e.icp_fit_score),
        qualification_tier=e.qualification_tier,
        company_summary=e.company_summary,
        recent_news=e.recent_news,
        talking_points="- " + "\n- ".join(e.talking_points),
        outreach_subject=e.outreach_subject,
        outreach_email=e.outreach_email,
        sources="\n".join(result.sources),
    )
    if result.degraded:
        out["status"] = f"{STATUS_ENRICHED} ({', '.join(result.degraded)})"
    return out


def apply_error(row: LeadRow, exc: Exception) -> dict:
    out = dict(row.raw)
    out["status"] = f"Error: {type(exc).__name__}"  # class name only - same rule as everywhere
    return out


def write_leads(path: str | Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in FIELDNAMES})
