"""Dataset input contracts. extra='forbid' on purpose: a typo'd field in a golden
set must fail at registration, not silently grade nothing (fail-loudly hygiene)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1)
    input: Any
    expected: Any | None = None
    provenance: Literal["authored", "mined"] = "authored"
    meta: dict[str, Any] = Field(default_factory=dict)


class DatasetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    cases: list[CaseIn] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _name_no_whitespace_shell(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("dataset name cannot be blank")
        return v

    @model_validator(mode="after")
    def _unique_case_keys(self) -> "DatasetIn":
        seen: set[str] = set()
        for case in self.cases:
            if case.key in seen:
                raise ValueError(f"duplicate case key: {case.key!r}")
            seen.add(case.key)
        return self
