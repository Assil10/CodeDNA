"""Python static analysis using the standard-library AST and explicit McCabe complexity."""

from __future__ import annotations

import ast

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


def resolve_python_relative(path: str, module: str | None, level: int) -> str | None:
    """Resolve Python relative imports against the containing package path."""
    parts = module_key(path).split(".")
    package_parts = parts[:-1]  # directory components of the current file
    climb = level - 1
    if climb > len(package_parts):
        return None
    base = package_parts[: len(package_parts) - climb] if climb else package_parts
    if module:
        base = [*base, *module.split(".")]
    return ".".join(base) if base else None


def cyclomatic_complexity(node: ast.AST) -> int:
    """Compute McCabe cyclomatic complexity for a function, excluding nested definitions."""
    score = 1

    def walk(current: ast.AST) -> None:
        nonlocal score
        for child in ast.iter_child_nodes(current):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(
                child,
                (
                    ast.If,
                    ast.For,
                    ast.AsyncFor,
                    ast.While,
                    ast.ExceptHandler,
                    ast.IfExp,
                    ast.match_case,
                ),
            ):
                score += 1
            elif isinstance(child, ast.BoolOp):
                score += len(child.values) - 1
            elif isinstance(child, ast.comprehension):
                score += 1 + len(child.ifs)
            walk(child)

    walk(node)
    return score


def _module_exports(tree: ast.Module) -> set[str]:
    exports: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "__all__"
                    and isinstance(node.value, (ast.List, ast.Tuple, ast.Set))
                ):
                    for element in node.value.elts:
                        if isinstance(element, ast.Constant) and isinstance(element.value, str):
                            exports.add(element.value)
    return exports


def _extract_imports(tree: ast.Module, path: str) -> tuple[list[ImportRecord], list[str]]:
    imports: list[ImportRecord] = []
    warnings: list[str] = []
    dynamic_seen = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(
                    ImportRecord(
                        from_module=alias.name,
                        imported_symbol=None,
                        raw_specifier=alias.name,
                        relation=RelationConfidence.CONFIRMED,
                        is_relative=False,
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            base = (
                resolve_python_relative(path, node.module, node.level)
                if node.level > 0
                else node.module
            )
            if not base:
                warnings.append(
                    f"Relative import at line {node.lineno} climbs above the repository root."
                )
                continue
            for alias in node.names:
                target = f"{base}.{alias.name}" if alias.name != "*" else base
                imports.append(
                    ImportRecord(
                        from_module=target,
                        imported_symbol=alias.name if alias.name != "*" else None,
                        raw_specifier="." * node.level + (node.module or ""),
                        relation=RelationConfidence.CONFIRMED,
                        is_relative=node.level > 0,
                    )
                )
        elif isinstance(node, ast.Call):
            func = node.func
            is_importlib = isinstance(func, ast.Attribute) and func.attr == "import_module"
            is_dunder_import = isinstance(func, ast.Name) and func.id == "__import__"
            if (is_importlib or is_dunder_import) and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    imports.append(
                        ImportRecord(
                            from_module=first.value,
                            raw_specifier=first.value,
                            relation=RelationConfidence.INFERRED,
                            is_relative=False,
                        )
                    )
                elif not dynamic_seen:
                    warnings.append(
                        "Dynamic import with non-literal argument cannot be resolved statically."
                    )
                    dynamic_seen = True
    return imports, warnings


def _extract_symbols(tree: ast.Module, exports: set[str]) -> list[SymbolRecord]:
    symbols: list[SymbolRecord] = []

    def visit(node: ast.AST, prefix: str, in_class: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                qualified = f"{prefix}.{child.name}" if prefix else child.name
                end_line = getattr(child, "end_lineno", child.lineno)
                symbols.append(
                    SymbolRecord(
                        name=child.name,
                        qualified_name=qualified,
                        kind=SymbolKind.CLASS,
                        start_line=child.lineno,
                        end_line=end_line,
                        loc=end_line - child.lineno + 1,
                        complexity=None,
                        is_exported=(not in_class and not child.name.startswith("_"))
                        or child.name in exports,
                    )
                )
                visit(child, qualified, True)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified = f"{prefix}.{child.name}" if prefix else child.name
                end_line = getattr(child, "end_lineno", child.lineno)
                symbols.append(
                    SymbolRecord(
                        name=child.name,
                        qualified_name=qualified,
                        kind=SymbolKind.METHOD if in_class else SymbolKind.FUNCTION,
                        start_line=child.lineno,
                        end_line=end_line,
                        loc=end_line - child.lineno + 1,
                        complexity=cyclomatic_complexity(child),
                        is_exported=(not in_class and not child.name.startswith("_"))
                        or child.name in exports,
                    )
                )
                visit(child, qualified, False)
            elif isinstance(child, (ast.Module, ast.If, ast.Try, ast.With, ast.AsyncWith, ast.For)):
                visit(child, prefix, in_class)

    visit(tree, "", False)
    return symbols


class PythonParser(LanguageParser):
    language = Language.PYTHON
    parser_version = "1.0.0"

    def parse(self, path: str, source: str) -> ParsedFile:
        normalized = normalize_path(path)
        try:
            tree = ast.parse(source, filename=normalized)
        except SyntaxError as exc:
            return ParsedFile(
                path=normalized,
                module=module_key(normalized),
                language=self.language,
                metrics=compute_metrics(source, []),
                parse_warnings=(f"Python syntax error at line {exc.lineno}: {exc.msg}",),
                parser_version=self.parser_version,
            )

        exports = _module_exports(tree)
        imports, warnings = _extract_imports(tree, normalized)
        symbols = _extract_symbols(tree, exports)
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
