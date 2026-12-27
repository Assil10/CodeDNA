"""Tests for static analysis orchestration and Git snapshot integration."""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.modules.git_intel.models import RepositorySource
from app.modules.git_intel.service import GitIntelligenceService
from app.modules.static_analysis.analyzer import StaticAnalysisService
from app.modules.static_analysis.languages import SUPPORTED_EXTENSIONS, detect_language, module_key
from tests.git_helpers import init_repo, run_git, write_file


def test_language_detection_and_module_keys() -> None:
    assert detect_language("pkg/a.py") == "python"
    assert detect_language("src/a.tsx") == "typescript"
    assert detect_language("src/a.jsx") == "javascript"
    assert detect_language("README.md") is None
    assert len(SUPPORTED_EXTENSIONS) == 9
    assert module_key("pkg\\sub\\a.py") == "pkg.sub.a"


def test_analyze_sources_limits_and_skips() -> None:
    sources = {
        "a.py": "import json\nx = 1\n",
        "b.ts": "export const x: number = 1;\n",
        "README.md": "# ignored",
        "broken.py": "def oops(:\n",
    }
    service = StaticAnalysisService()
    result = service.analyze_sources(sources, max_files=2)
    assert len(result.files) == 2
    assert any("truncated" in w.lower() for w in result.warnings)
    full_result = service.analyze_sources(sources)
    assert any("syntax error" in w.lower() for w in full_result.warnings)
    assert full_result.skipped_files["README.md"] == "unsupported language"


def test_analyze_historical_git_snapshot(tmp_path: Path) -> None:
    repo_path = init_repo(tmp_path / "imports" / "sample")
    write_file(
        repo_path, "pkg/app.py", "from . import helper\n\ndef main():\n    return helper.value\n"
    )
    write_file(repo_path, "pkg/helper.py", "value = 42\n")
    write_file(
        repo_path,
        "web/index.ts",
        'import { value } from "../pkg/helper";\nexport const v = value;\n',
    )
    write_file(repo_path, "assets/data.bin", bytes([0, 1, 2]))
    run_git(repo_path, "add", ".")
    run_git(repo_path, "commit", "-qm", "initial")

    git_service = GitIntelligenceService(Settings(_env_file=None, clone_root=tmp_path / "imports"))
    with git_service.open_repository(RepositorySource(kind="local", value=str(repo_path))) as repo:
        sha = git_service.extract_history(repo).commits[0].commit.sha
        result = StaticAnalysisService().analyze_repository(repo, sha)

    assert len(result.files) == 3
    assert result.skipped_files["assets/data.bin"] == "unsupported language"
    modules = {f.module for f in result.files}
    assert {"pkg.app", "pkg.helper", "web.index"} == modules
    imports = {i.from_module for f in result.files for i in f.imports}
    assert "pkg.helper" in imports
