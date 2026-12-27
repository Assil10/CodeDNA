"""Shared parser contract and metric helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable

from app.modules.static_analysis.models import ComplexityMetrics, Language, ParsedFile, SymbolRecord


class LanguageParser(ABC):
    """Interface implemented by every language parser."""

    language: Language
    parser_version: str

    @abstractmethod
    def parse(self, path: str, source: str) -> ParsedFile:
        """Parse one source file into the language-independent IR."""


def count_sloc(source: str) -> int:
    """Count non-blank, non-comment source lines (language-agnostic approximation)."""
    sloc = 0
    in_block_comment = False
    for raw in source.splitlines():
        line = raw.strip()
        if not line:
            continue
        if in_block_comment:
            if "*/" in line:
                in_block_comment = False
                after = line.split("*/", 1)[1].strip()
                if after and not after.startswith("//"):
                    sloc += 1
            continue
        if line.startswith(("/*", "/**")):
            if "*/" not in line:
                in_block_comment = True
            continue
        if line.startswith(("#", "//", "*", "<!--")):
            continue
        sloc += 1
    return sloc


def compute_metrics(
    source: str,
    symbols: Iterable[SymbolRecord],
    *,
    complexity_by_qualified_name: dict[str, int] | None = None,
) -> ComplexityMetrics:
    """Aggregate file-level complexity from extracted symbols.

    File cyclomatic complexity is defined as the maximum cyclomatic complexity
    of any function/method in the file (1 if none). This is an intentional,
    documented choice so a file's complexity is not dominated by its size.
    """
    symbol_list = list(symbols)
    complexities = [
        c.complexity
        for c in symbol_list
        if c.complexity is not None
        and c.kind in ("function", "method")
        and (
            complexity_by_qualified_name is None or c.qualified_name in complexity_by_qualified_name
        )
    ]
    functions = sum(1 for c in symbol_list if c.kind in ("function", "method"))
    classes = sum(1 for c in symbol_list if c.kind == "class")
    return ComplexityMetrics(
        loc=len(source.splitlines()),
        sloc=count_sloc(source),
        cyclomatic=max(complexities, default=1),
        max_function_complexity=max(complexities, default=None),
        mean_function_complexity=(
            round(sum(complexities) / len(complexities), 2) if complexities else None
        ),
        function_count=functions,
        class_count=classes,
    )
