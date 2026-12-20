"""CSV layer: roundtrip, idempotent skip, per-row error isolation."""

from lead_enrichment.csv_io import (
    already_enriched,
    apply_error,
    apply_result,
    read_leads,
    write_leads,
)
from lead_enrichment.pipeline import EnrichmentResult
from lead_enrichment.schemas import LeadEnrichment

CSV_TEXT = (
    "company_name,website,contact_name,contact_role,notes,status\n"
    "Linear,https://linear.app,Sarah Chen,VP of Operations,Demo request,New\n"
    "Supabase,https://supabase.com,Marcus Rivera,Head of DevMktg,Conference,Enriched\n"
    ",,,,,\n"  # garbage line: no company_name
)


def _enrichment() -> LeadEnrichment:
    return LeadEnrichment(
        icp_fit_score=8, qualification_tier="Hot", qualification_reason="SaaS.",
        company_summary="Builds dev tools.", recent_news="None found in evidence.",
        talking_points=["A", "B", "C"], outreach_subject="Hello",
        outreach_email="Hi there...",
    )


def test_read_skips_garbage_and_parses_leads(tmp_path):
    p = tmp_path / "leads.csv"
    p.write_text(CSV_TEXT, encoding="utf-8")
    rows = read_leads(p)
    assert [r.lead.company_name for r in rows] == ["Linear", "Supabase"]


def test_read_survives_bom(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_bytes(b"\xef\xbb\xbf" + CSV_TEXT.encode("utf-8"))
    assert read_leads(p)[0].lead.company_name == "Linear"


def test_already_enriched_skip_is_case_insensitive(tmp_path):
    p = tmp_path / "leads.csv"
    p.write_text(CSV_TEXT, encoding="utf-8")
    rows = read_leads(p)
    assert not already_enriched(rows[0])
    assert already_enriched(rows[1])


def test_apply_result_fills_columns_and_flags_degrades(tmp_path):
    p = tmp_path / "leads.csv"
    p.write_text(CSV_TEXT, encoding="utf-8")
    row = read_leads(p)[0]
    clean = apply_result(row, EnrichmentResult(enrichment=_enrichment(),
                                               sources=["https://a.com"], degraded=[]))
    assert clean["status"] == "Enriched"
    assert clean["talking_points"] == "- A\n- B\n- C"
    assert clean["sources"] == "https://a.com"
    flagged = apply_result(row, EnrichmentResult(enrichment=_enrichment(),
                                                 sources=[], degraded=["fetch_failed:TimeoutError"]))
    assert flagged["status"] == "Enriched (fetch_failed:TimeoutError)"


def test_apply_error_marks_class_name_only(tmp_path):
    p = tmp_path / "leads.csv"
    p.write_text(CSV_TEXT, encoding="utf-8")
    row = read_leads(p)[0]
    out = apply_error(row, RuntimeError("secret internal detail"))
    assert out["status"] == "Error: RuntimeError"
    assert "secret" not in out["status"]


def test_write_then_read_roundtrip(tmp_path):
    p_in = tmp_path / "leads.csv"
    p_in.write_text(CSV_TEXT, encoding="utf-8")
    rows = read_leads(p_in)
    enriched = apply_result(rows[0], EnrichmentResult(enrichment=_enrichment(),
                                                      sources=["https://a.com"], degraded=[]))
    p_out = tmp_path / "out.csv"
    write_leads(p_out, [enriched, rows[1].raw])
    back = read_leads(p_out)
    assert already_enriched(back[0])
    assert back[1].lead.company_name == "Supabase"
