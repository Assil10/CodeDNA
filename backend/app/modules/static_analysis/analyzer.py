"""Static analysis orchestration for source dictionaries and Git snapshots."""

from __future__ import annotations

from collections.abc import Mapping

from app.modules.git_intel.git_repository import GitRepository
from app.modules.static_analysis.languages import detect_language
from app.modules.static_analysis.models import AnalysisResult, ParsedFile
from app.modules.static_analysis.parsers.registry import DEFAULT_REGISTRY, ParserRegistry


class StaticAnalysisService:
    """Parse supported source files into a consistent, inspectable IR."""

    def __init__(
        self,
        registry: ParserRegistry | None = None,
        *,
        max_file_bytes: int = 2 * 1024 * 1024,
    ) -> None:
        self._registry = registry or DEFAULT_REGISTRY
        self._max_file_bytes = max_file_bytes

    def analyze_sources(
        self,
        sources: Mapping[str, str],
        *,
        max_files: int | None = None,
    ) -> AnalysisResult:
        files: list[ParsedFile] = []
        warnings: list[str] = []
        skipped: dict[str, str] = {}

        for path, source in sorted(sources.items()):
            if max_files is not None and len(files) >= max_files:
                warnings.append(f"Analysis truncated at {max_files} files.")
                break
            parser = self._registry.parser_for(path)
            if parser is None:
                skipped[path] = "unsupported language"
                continue
            try:
                parsed = parser.parse(path, source)
            except Exception as exc:
                skipped[path] = "parser failure"
                warnings.append(f"{path}: parser failed ({type(exc).__name__})")
                continue
            files.append(parsed)
            for warning in parsed.parse_warnings:
                warnings.append(f"{path}: {warning}")

        return AnalysisResult(files=tuple(files), warnings=tuple(warnings), skipped_files=skipped)

    def analyze_repository(
        self,
        repository: GitRepository,
        commit_sha: str,
        *,
        max_files: int | None = None,
    ) -> AnalysisResult:
        """Analyze a historical Git tree without checking out any files."""
        snapshot = repository.list_files(commit_sha, max_files=max_files)
        warnings = list(snapshot.warnings)
        skipped: dict[str, str] = {}
        sources: dict[str, str] = {}

        for path, entry in sorted(snapshot.entries.items()):
            if detect_language(path) is None:
                skipped[path] = "unsupported language"
                continue
            if entry.size_bytes > self._max_file_bytes:
                skipped[path] = "file exceeds size limit"
                continue
            try:
                text = repository.read_text(commit_sha, path, max_bytes=self._max_file_bytes)
            except Exception as exc:
                skipped[path] = "unreadable blob"
                warnings.append(f"{path}: blob read failed ({type(exc).__name__})")
                continue
            if text is None:
                skipped[path] = "binary or symlink"
                continue
            sources[path] = text

        result = self.analyze_sources(sources, max_files=max_files)
        skipped.update(result.skipped_files)
        return AnalysisResult(
            files=result.files,
            warnings=tuple([*warnings, *result.warnings]),
            skipped_files=skipped,
        )
