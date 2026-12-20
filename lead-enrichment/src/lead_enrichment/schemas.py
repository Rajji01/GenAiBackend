"""Typed contracts: the incoming lead and the structured enrichment.

The enrichment schema mirrors the reference project's JSON Schema (same keys,
same ICP semantics) so its outputs are drop-in comparable - but it is a
Pydantic model, so the LLM's reply is VALIDATED, not trusted: a score of 0
or 11, an invented tier, or an extra field all fail loudly at the boundary.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

QualificationTier = Literal["Hot", "Warm", "Cold / Disqualify"]


class Lead(BaseModel):
    """One row of the incoming sheet/CSV - the reference's input contract."""

    model_config = ConfigDict(extra="ignore")

    company_name: str = Field(min_length=1, max_length=200)
    website: str = Field(default="", max_length=500)
    contact_name: str = Field(default="", max_length=200)
    contact_role: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=2000)


class LeadEnrichment(BaseModel):
    """The LLM's structured answer - same keys as the reference JSON Schema."""

    model_config = ConfigDict(extra="forbid")

    icp_fit_score: int = Field(ge=1, le=10)
    qualification_tier: QualificationTier
    qualification_reason: str = Field(min_length=1, max_length=1000)
    company_summary: str = Field(min_length=1, max_length=2000)
    recent_news: str = Field(default="", max_length=2000)
    talking_points: list[str] = Field(min_length=1, max_length=5)
    outreach_subject: str = Field(min_length=1, max_length=120)
    outreach_email: str = Field(min_length=1, max_length=2000)

    @field_validator("talking_points")
    @classmethod
    def _strip_empty_points(cls, points: list[str]) -> list[str]:
        cleaned = [p.strip() for p in points if p.strip()]
        if not cleaned:
            raise ValueError("talking_points must contain at least one non-empty point")
        return cleaned
