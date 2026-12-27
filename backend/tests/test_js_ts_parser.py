"""Unit tests for Tree-sitter JavaScript / TypeScript parsing."""

from __future__ import annotations

from app.modules.static_analysis.models import Language, RelationConfidence, SymbolKind
from app.modules.static_analysis.parsers.registry import ParserRegistry

JS_SAMPLE = """import React, { useState } from "react";
import helper from "../lib/helper.js";
export const add = (a, b) => (a && b) ? a + b : 0;
export class Controller {
  handle(x) {
    if (x) { for (let i = 0; i < 2; i++) {} }
    return require("fs");
  }
}
const lazy = () => import("./lazy");
"""

TS_SAMPLE = """import type { Config } from "./types";
export interface Options { retries: number }
export type Handler = (cfg: Config) => void;
export abstract class Base { abstract run(): void; }
export async function load(url: string): Promise<string> { return url; }
"""


def test_javascript_imports_and_relative_resolution() -> None:
    parsed = ParserRegistry().parser_for("src/components/Button.jsx")
    assert parsed is not None
    result = parsed.parse("src/components/Button.jsx", JS_SAMPLE)
    assert result.language == Language.JAVASCRIPT
    assert result.module == "src.components.Button"
    imports = {(i.from_module, i.relation, i.is_relative) for i in result.imports}
    assert ("react", RelationConfidence.CONFIRMED, False) in imports
    assert ("src.lib.helper", RelationConfidence.CONFIRMED, True) in imports
    assert ("fs", RelationConfidence.CONFIRMED, False) in imports
    assert ("src.components.lazy", RelationConfidence.INFERRED, True) in imports


def test_javascript_symbols_and_complexity() -> None:
    parser = ParserRegistry().parser_for("src/controller.js")
    assert parser is not None
    result = parser.parse("src/controller.js", JS_SAMPLE)
    symbols = {s.qualified_name: s for s in result.symbols}
    assert "add" in symbols
    assert symbols["add"].kind == SymbolKind.FUNCTION
    assert symbols["add"].is_exported is True
    assert symbols["add"].complexity == 3
    assert "Controller" in symbols
    assert symbols["Controller"].kind == SymbolKind.CLASS
    assert symbols["Controller.handle"].kind == SymbolKind.METHOD
    assert result.metrics.function_count == 3
    assert result.metrics.class_count == 1


def test_typescript_interfaces_types_and_classes() -> None:
    parser = ParserRegistry().parser_for("src/app.ts")
    assert parser is not None
    result = parser.parse("src/app.ts", TS_SAMPLE)
    assert result.language == Language.TYPESCRIPT
    names = {s.name: s.kind for s in result.symbols}
    assert names["Options"] == SymbolKind.INTERFACE
    assert names["Handler"] == SymbolKind.TYPE_ALIAS
    assert names["Base"] == SymbolKind.CLASS
    assert names["load"] == SymbolKind.FUNCTION
    assert any(i.from_module == "src.types" and i.is_relative for i in result.imports)


def test_tsx_grammar_and_dynamic_require() -> None:
    parser = ParserRegistry().parser_for("src/View.tsx")
    assert parser is not None
    result = parser.parse(
        "src/View.tsx", "export const View = () => <div>ok</div>;\nconst m = require(name);\n"
    )
    assert any(s.name == "View" for s in result.symbols)
    assert any(
        i.from_module == "<dynamic>" and i.relation == RelationConfidence.INFERRED
        for i in result.imports
    )


def test_syntax_errors_produce_warning_without_crashing() -> None:
    parser = ParserRegistry().parser_for("bad.ts")
    assert parser is not None
    result = parser.parse("bad.ts", "export const = ;")
    assert any("syntax" in warning.lower() for warning in result.parse_warnings)
