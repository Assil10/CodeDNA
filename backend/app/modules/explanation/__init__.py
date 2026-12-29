"""Module G — Grounded natural-language explanations from stored evidence."""

from app.modules.explanation.engine import ExplanationEngine
from app.modules.explanation.models import EvidenceLine, GroundedExplanation

__all__ = ["EvidenceLine", "ExplanationEngine", "GroundedExplanation"]
