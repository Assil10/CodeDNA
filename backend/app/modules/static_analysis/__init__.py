"""Module B — Static code structure and complexity analysis."""

from app.modules.static_analysis.analyzer import StaticAnalysisService
from app.modules.static_analysis.languages import SUPPORTED_EXTENSIONS, detect_language, module_key
from app.modules.static_analysis.models import (
    AnalysisResult,
    ComplexityMetrics,
    ImportRecord,
    Language,
    ParsedFile,
    RelationConfidence,
    SymbolRecord,
)

__all__ = [
    "SUPPORTED_EXTENSIONS",
    "AnalysisResult",
    "ComplexityMetrics",
    "ImportRecord",
    "Language",
    "ParsedFile",
    "RelationConfidence",
    "StaticAnalysisService",
    "SymbolRecord",
    "detect_language",
    "module_key",
]
