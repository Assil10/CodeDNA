"""Unit tests for Python AST parsing, imports, symbols, and complexity."""

from __future__ import annotations

import ast

from radon.complexity import cc_visit

from app.modules.static_analysis.models import Language, RelationConfidence, SymbolKind
from app.modules.static_analysis.parsers.python_parser import PythonParser, cyclomatic_complexity

SAMPLE = '''"""Example module."""
import os
import json as js
from . import utils
from ..core.config import Settings
from pkg.services import run as run_service
import importlib

__all__ = ["public_fn"]


class Service:
    def handle(self, value):
        if value and (value > 0 or value < -1):
            for item in value:
                pass
        return 1

    def _private(self):
        return 2


def public_fn(items):
    return [x for x in items if x > 0]
'''


def test_python_imports_and_relative_resolution() -> None:
    parsed = PythonParser().parse("pkg/modules/example.py", SAMPLE)
    assert parsed.language == Language.PYTHON
    assert parsed.module == "pkg.modules.example"
    targets = {(i.from_module, i.relation) for i in parsed.imports}
    assert ("os", RelationConfidence.CONFIRMED) in targets
    assert ("json", RelationConfidence.CONFIRMED) in targets
    assert ("pkg.modules.utils", RelationConfidence.CONFIRMED) in targets
    assert ("pkg.core.config.Settings", RelationConfidence.CONFIRMED) in targets
    assert ("pkg.services.run", RelationConfidence.CONFIRMED) in targets
    assert all(i.relation == RelationConfidence.CONFIRMED for i in parsed.imports)
    assert any(i.imported_symbol == "Settings" for i in parsed.imports)
    assert any(i.is_relative for i in parsed.imports)


def test_python_symbols_and_exports() -> None:
    parsed = PythonParser().parse("pkg/modules/example.py", SAMPLE)
    symbols = {s.qualified_name: s for s in parsed.symbols}
    assert "Service" in symbols
    assert symbols["Service"].kind == SymbolKind.CLASS
    assert symbols["Service"].is_exported is True
    assert symbols["Service.handle"].kind == SymbolKind.METHOD
    assert symbols["Service.handle"].is_exported is False
    assert symbols["public_fn"].kind == SymbolKind.FUNCTION
    assert symbols["public_fn"].is_exported is True
    assert symbols["public_fn"].complexity == 3
    assert parsed.metrics.class_count == 1
    assert parsed.metrics.function_count == 3
    assert parsed.metrics.sloc > 0
    assert parsed.metrics.loc == len(SAMPLE.splitlines())


def test_python_complexity_matches_radon_mccabe() -> None:
    tree = ast.parse(SAMPLE)
    functions = [
        node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    radon_scores = {item.name: item.complexity for item in cc_visit(SAMPLE)}
    for func in functions:
        assert cyclomatic_complexity(func) == radon_scores[func.name]


def test_dynamic_import_is_inferred() -> None:
    source = 'mod = importlib.import_module("dynamic.pkg")\nother = __import__(name)\n'
    parsed = PythonParser().parse("a.py", source)
    inferred = [i for i in parsed.imports if i.relation == RelationConfidence.INFERRED]
    assert len(inferred) == 1
    assert inferred[0].from_module == "dynamic.pkg"
    assert parsed.parse_warnings


def test_syntax_error_is_reported_not_crashed() -> None:
    parsed = PythonParser().parse("broken.py", "def oops(:\n")
    assert parsed.parse_warnings
    assert "syntax error" in parsed.parse_warnings[0].lower()
    assert parsed.imports == ()
