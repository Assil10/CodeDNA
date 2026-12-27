"""Registry mapping file paths to language parsers."""

from __future__ import annotations

from pathlib import PurePosixPath

from app.modules.static_analysis.languages import detect_language, normalize_path
from app.modules.static_analysis.models import Language
from app.modules.static_analysis.parsers.base import LanguageParser
from app.modules.static_analysis.parsers.python_parser import PythonParser
from app.modules.static_analysis.parsers.tree_sitter_js import TreeSitterJSParser


class ParserRegistry:
    """Extensible registry: add a language by registering an additional parser."""

    def __init__(self) -> None:
        self._parsers: dict[tuple[Language, str], LanguageParser] = {
            (Language.PYTHON, ""): PythonParser(),
            (Language.JAVASCRIPT, ""): TreeSitterJSParser(Language.JAVASCRIPT),
            (Language.TYPESCRIPT, ""): TreeSitterJSParser(Language.TYPESCRIPT),
            (Language.TYPESCRIPT, ".tsx"): TreeSitterJSParser(Language.TYPESCRIPT, is_tsx=True),
        }

    def register(self, language: Language, parser: LanguageParser, suffix: str = "") -> None:
        self._parsers[(language, suffix)] = parser

    def parser_for(self, path: str) -> LanguageParser | None:
        language = detect_language(path)
        if language is None:
            return None
        suffix = PurePosixPath(normalize_path(path)).suffix.lower()
        return self._parsers.get(
            (language, ".tsx" if suffix == ".tsx" else "")
        ) or self._parsers.get((language, ""))


DEFAULT_REGISTRY = ParserRegistry()
