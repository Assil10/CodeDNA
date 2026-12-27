"""JavaScript / TypeScript / TSX analysis using Tree-sitter grammars."""

from __future__ import annotations

from pathlib import PurePosixPath

import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language as TsLanguage
from tree_sitter import Node, Parser

from app.modules.static_analysis.languages import module_key, normalize_path
from app.modules.static_analysis.models import (
    ImportRecord,
    Language,
    ParsedFile,
    RelationConfidence,
    SymbolKind,
    SymbolRecord,
)
from app.modules.static_analysis.parsers.base import LanguageParser, compute_metrics

_PARSER_VERSION = "1.0.0"
_LANGUAGE_CACHE: dict[tuple[Language, bool], TsLanguage] = {}

_DECL_KINDS: dict[str, SymbolKind] = {
    "function_declaration": SymbolKind.FUNCTION,
    "generator_function_declaration": SymbolKind.FUNCTION,
    "class_declaration": SymbolKind.CLASS,
    "abstract_class_declaration": SymbolKind.CLASS,
    "interface_declaration": SymbolKind.INTERFACE,
    "type_alias_declaration": SymbolKind.TYPE_ALIAS,
    "enum_declaration": SymbolKind.ENUM,
}
_CLASS_LIKE = {"class_declaration", "abstract_class_declaration", "interface_declaration"}
_FUNCTION_LIKE = {
    "function_declaration",
    "generator_function_declaration",
    "arrow_function",
    "function_expression",
}
_METHOD_LIKE = {"method_definition", "method_signature", "abstract_method_signature"}
_DECISION_TYPES = {
    "if_statement",
    "for_statement",
    "for_in_statement",
    "while_statement",
    "do_statement",
    "ternary_expression",
    "catch_clause",
}


def _ts_language(language: Language, is_tsx: bool) -> TsLanguage:
    key = (language, is_tsx)
    if key not in _LANGUAGE_CACHE:
        if language == Language.JAVASCRIPT:
            _LANGUAGE_CACHE[key] = TsLanguage(tree_sitter_javascript.language())
        elif is_tsx:
            _LANGUAGE_CACHE[key] = TsLanguage(tree_sitter_typescript.language_tsx())
        else:
            _LANGUAGE_CACHE[key] = TsLanguage(tree_sitter_typescript.language_typescript())
    return _LANGUAGE_CACHE[key]


def _text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _string_literal(node: Node | None, source: bytes) -> str | None:
    if node is None:
        return None
    if node.type == "string":
        for child in node.children:
            if child.type == "string_fragment":
                return _text(child, source)
        raw = _text(node, source)
        if len(raw) >= 2:
            return raw[1:-1]
        return None
    if node.type == "template_string":
        if any(child.type == "template_substitution" for child in node.children):
            return None
        raw = _text(node, source)
        return raw[1:-1] if len(raw) >= 2 else None
    return None


def _resolve_specifier(path: str, specifier: str) -> tuple[str, bool]:
    if not specifier.startswith(("./", "../")):
        return specifier, False
    parts = list(PurePosixPath(normalize_path(path)).parent.parts)
    for segment in specifier.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if parts:
                parts.pop()
            continue
        parts.append(segment)
    stem = PurePosixPath("/".join(parts)).with_suffix("")
    return ".".join(stem.parts), True


def _cyclomatic(node: Node, source: bytes) -> int:
    score = 1

    def walk(current: Node) -> None:
        nonlocal score
        for child in current.children:
            if child.type in _FUNCTION_LIKE or child.type in (
                "class_declaration",
                "abstract_class_declaration",
            ):
                continue
            if child.type in _DECISION_TYPES or (
                child.type == "switch_case" and child.children and child.children[0].type == "case"
            ):
                score += 1
            elif child.type == "binary_expression":
                operator = child.child_by_field_name("operator")
                if operator is not None and _text(operator, source) in ("&&", "||", "??"):
                    score += 1
            walk(child)

    walk(node)
    return score


def _extract_imports(root: Node, source: bytes, path: str) -> list[ImportRecord]:
    imports: list[ImportRecord] = []

    def add(specifier: str, relation: RelationConfidence) -> None:
        from_module, is_relative = _resolve_specifier(path, specifier)
        imports.append(
            ImportRecord(
                from_module=from_module,
                raw_specifier=specifier,
                relation=relation,
                is_relative=is_relative,
            )
        )

    def walk(node: Node) -> None:
        if node.type == "import_statement" or node.type == "export_statement":
            spec = _string_literal(node.child_by_field_name("source"), source)
            if spec is not None:
                add(spec, RelationConfidence.CONFIRMED)
        elif node.type == "call_expression":
            func = node.child_by_field_name("function")
            args = node.child_by_field_name("arguments")
            if func is not None and args is not None:
                func_name = _text(func, source)
                if func_name in ("require", "import"):
                    first_arg = next(
                        (
                            child
                            for child in args.children
                            if child.type != "(" and child.type != ")"
                        ),
                        None,
                    )
                    spec = _string_literal(first_arg, source)
                    if spec is not None:
                        relation = (
                            RelationConfidence.CONFIRMED
                            if func_name == "require"
                            else RelationConfidence.INFERRED
                        )
                        add(spec, relation)
                    else:
                        imports.append(
                            ImportRecord(
                                from_module="<dynamic>",
                                raw_specifier="<dynamic>",
                                relation=RelationConfidence.INFERRED,
                                is_relative=False,
                            )
                        )
        for child in node.children:
            walk(child)

    walk(root)
    return imports


def _node_name(node: Node, source: bytes) -> str | None:
    name_node = node.child_by_field_name("name")
    if name_node is not None and name_node.type in (
        "identifier",
        "type_identifier",
        "property_identifier",
        "string",
    ):
        return _string_literal(name_node, source) or _text(name_node, source)
    for child in node.children:
        if child.type in ("identifier", "type_identifier", "property_identifier"):
            return _text(child, source)
    return None


def _extract_symbols(root: Node, source: bytes, path: str) -> list[SymbolRecord]:
    symbols: list[SymbolRecord] = []

    def add(
        name: str,
        qualified: str,
        kind: SymbolKind,
        start_node: Node,
        end_node: Node,
        complexity: int | None,
        is_exported: bool,
    ) -> None:
        start_line = start_node.start_point[0] + 1
        end_line = end_node.end_point[0] + 1
        symbols.append(
            SymbolRecord(
                name=name,
                qualified_name=qualified,
                kind=kind,
                start_line=start_line,
                end_line=end_line,
                loc=end_line - start_line + 1,
                complexity=complexity,
                is_exported=is_exported,
            )
        )

    def is_exported_node(node: Node) -> bool:
        current: Node | None = node
        for _ in range(3):
            if current is None:
                return False
            if current.type == "export_statement":
                return True
            current = current.parent
        return False

    def walk(node: Node, class_prefix: str) -> None:
        is_exported = is_exported_node(node)
        if node.type in _DECL_KINDS:
            name = _node_name(node, source)
            if name:
                qualified = f"{class_prefix}.{name}" if class_prefix else name
                body = node.child_by_field_name("body") or node
                complexity = 1 if node.type in _CLASS_LIKE else _cyclomatic(body, source)
                add(name, qualified, _DECL_KINDS[node.type], node, body, complexity, is_exported)
                next_prefix = qualified if node.type in _CLASS_LIKE else class_prefix
                for child in node.children:
                    walk(child, next_prefix)
            return
        if node.type == "variable_declarator":
            name = _node_name(node, source)
            value = node.child_by_field_name("value")
            if name and value is not None and value.type in _FUNCTION_LIKE:
                qualified = f"{class_prefix}.{name}" if class_prefix else name
                add(
                    name,
                    qualified,
                    SymbolKind.METHOD if class_prefix else SymbolKind.FUNCTION,
                    node,
                    value,
                    _cyclomatic(value, source),
                    is_exported,
                )
        elif node.type in _METHOD_LIKE:
            name = _node_name(node, source)
            if name and class_prefix:
                add(
                    name,
                    f"{class_prefix}.{name}",
                    SymbolKind.METHOD,
                    node,
                    node,
                    _cyclomatic(node, source),
                    is_exported,
                )
        for child in node.children:
            walk(child, class_prefix)

    walk(root, "")
    return symbols


class TreeSitterJSParser(LanguageParser):
    """Parser for JS/JSX/TS/TSX files using pinned Tree-sitter grammars."""

    parser_version = _PARSER_VERSION

    def __init__(self, language: Language, *, is_tsx: bool = False) -> None:
        self.language = language
        self.is_tsx = is_tsx

    def parse(self, path: str, source: str) -> ParsedFile:
        normalized = normalize_path(path)
        raw = source.encode("utf-8", errors="replace")
        parser = Parser(_ts_language(self.language, self.is_tsx))
        tree = parser.parse(raw)
        warnings: list[str] = []
        if tree.root_node.has_error:
            warnings.append("Tree-sitter reported syntax errors; extraction may be partial.")

        imports = _extract_imports(tree.root_node, raw, normalized)
        symbols = _extract_symbols(tree.root_node, raw, normalized)
        return ParsedFile(
            path=normalized,
            module=module_key(normalized),
            language=self.language,
            imports=tuple(imports),
            symbols=tuple(symbols),
            metrics=compute_metrics(source, symbols),
            parse_warnings=tuple(warnings),
            parser_version=self.parser_version,
        )
