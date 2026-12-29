"""Schemas for grounded, evidence-derived explanations."""

from __future__ import annotations

from pydantic import BaseModel, Field


class EvidenceLine(BaseModel):
    kind: str
    reference: str
    detail: str


class GroundedExplanation(BaseModel):
    subject: str
    kind: str
    summary: str
    formula: str | None = None
    assumptions: tuple[str, ...] = ()
    evidence_lines: tuple[EvidenceLine, ...] = ()
    suggested_investigation: str | None = None
    confidence_note: str
    limitations: tuple[str, ...] = ()
    grounded_in: tuple[str, ...] = Field(default_factory=tuple)
