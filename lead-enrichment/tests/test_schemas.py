"""Schema boundary: the LLM's reply is validated, never trusted."""

import pytest
from pydantic import ValidationError

from lead_enrichment.schemas import Lead, LeadEnrichment

VALID = dict(
    icp_fit_score=7, qualification_tier="Warm", qualification_reason="r",
    company_summary="s", recent_news="", talking_points=["a"],
    outreach_subject="subj", outreach_email="body",
)


def test_score_bounds_enforced():
    for bad in (0, 11):
        with pytest.raises(ValidationError):
            LeadEnrichment(**{**VALID, "icp_fit_score": bad})


def test_invented_tier_rejected():
    with pytest.raises(ValidationError):
        LeadEnrichment(**{**VALID, "qualification_tier": "Scorching"})


def test_extra_fields_rejected():
    with pytest.raises(ValidationError):
        LeadEnrichment(**{**VALID, "bonus_field": "smuggled"})


def test_blank_talking_points_rejected():
    with pytest.raises(ValidationError):
        LeadEnrichment(**{**VALID, "talking_points": ["  ", ""]})


def test_lead_requires_company_name_but_ignores_sheet_extras():
    with pytest.raises(ValidationError):
        Lead(company_name="")
    lead = Lead.model_validate({"company_name": "X", "status": "New", "icp_fit_score": ""})
    assert lead.company_name == "X"
