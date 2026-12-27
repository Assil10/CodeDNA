"""Language-independent intermediate representation emitted by all parsers."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class Language(StrEnum):
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"


class RelationConfidence(StrEnum):
    CONFIRMED = "confirmed"
    INFERRED = "inferred"


class ImportRecord(BaseModel):
    from_module: str
    imported_symbol: str | None = None
    raw_specifier: str
    relation: RelationConfidence = RelationConfidence.CONFIRMED
    is_relative: bool = False


class SymbolKind(StrEnum):
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    INTERFACE = "interface"
    TYPE_ALIAS = "type_alias"
    ENUM = "enum"


class SymbolRecord(BaseModel):
    name: str
    qualified_name: str
    kind: SymbolKind
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    loc: int = Field(ge=1)
    complexity: int | None = Field(default=None, ge=1)
    is_exported: bool = False


class ComplexityMetrics(BaseModel):
    loc: int = Field(ge=0)
    sloc: int = Field(ge=0)
    cyclomatic: int = Field(default=1, ge=1)
    max_function_complexity: int | None = Field(default=None, ge=1)
    mean_function_complexity: float | None = Field(default=None, ge=1)
    function_count: int = Field(default=0, ge=0)
    class_count: int = Field(default=0, ge=0)


class ParsedFile(BaseModel):
    path: str
    module: str
    language: Language
    imports: tuple[ImportRecord, ...] = ()
    symbols: tuple[SymbolRecord, ...] = ()
    metrics: ComplexityMetrics
    parse_warnings: tuple[str, ...] = ()
    parser_version: str = "1.0.0"


class AnalysisResult(BaseModel):
    files: tuple[ParsedFile, ...] = ()
    warnings: tuple[str, ...] = ()
    skipped_files: dict[str, str] = Field(default_factory=dict)
