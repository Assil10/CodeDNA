"""Module D — Historical churn, rename resolution, co-change, and temporal snapshots."""

from app.modules.evolution.engine import EvolutionEngine
from app.modules.evolution.models import (
    CoChangeEdge,
    EvolutionAnalysis,
    EvolutionSnapshot,
    EvolutionSummary,
    FileChurnMetrics,
    FileSnapshotStats,
)

__all__ = [
    "CoChangeEdge",
    "EvolutionAnalysis",
    "EvolutionEngine",
    "EvolutionSnapshot",
    "EvolutionSummary",
    "FileChurnMetrics",
    "FileSnapshotStats",
]
