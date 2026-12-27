"""End-to-end test: real Git history through graph, evolution, and deterministic risk."""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.modules.evolution.engine import EvolutionEngine
from app.modules.git_intel.models import RepositorySource
from app.modules.git_intel.service import GitIntelligenceService
from app.modules.graph.service import GraphService
from app.modules.risk.engine import RiskEngine
from app.modules.static_analysis.analyzer import StaticAnalysisService
from tests.git_helpers import init_repo, run_git, write_file


def test_full_deterministic_risk_pipeline(tmp_path: Path) -> None:
    repo = init_repo(tmp_path / "imports" / "app-repo")
    write_file(repo, "pkg/core.py", "def a(x):\n    return x + 1\n")
    write_file(repo, "pkg/api.py", "from . import core\n\ndef call(x):\n    return core.a(x)\n")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-qm", "initial")

    for index in range(4):
        body = (
            "def a(x):\n"
            + "".join(f"    if x == {branch}:\n        x += 1\n" for branch in range(22 + index))
            + "    return x\n"
        )
        write_file(repo, "pkg/core.py", body)
        write_file(
            repo,
            "pkg/api.py",
            f"from . import core\n\ndef call(x):\n    return core.a(x) + {index}\n",
        )
        run_git(repo, "add", ".")
        run_git(repo, "commit", "-qm", f"iter {index}")

    git_service = GitIntelligenceService(Settings(_env_file=None, clone_root=tmp_path / "imports"))
    with git_service.open_repository(RepositorySource(kind="local", value=str(repo))) as repository:
        history = git_service.extract_history(repository)
        head = git_service.inspect(repository).head_sha
        assert head is not None
        analysis = StaticAnalysisService().analyze_repository(repository, head)

    graph = GraphService().build(analysis, commit_sha=head)
    evolution = EvolutionEngine().analyze(history)
    first = RiskEngine().assess(graph, evolution, history=history, commit_sha=head)
    second = RiskEngine().assess(graph, evolution, history=history, commit_sha=head)
    assert first == second
    assert first.commit_sha == head
    assert first.history_commits == 5
    assert first.findings
    assert any(f.target == "pkg/core.py" for f in first.findings)
    assert any(item.kind == "commit" for f in first.findings for item in f.evidence)
    assert all(
        f.formula_version == "1.0.0" and f.evidence and f.explanation for f in first.findings
    )


def test_empty_history_produces_no_findings(tmp_path: Path) -> None:
    from app.modules.evolution.engine import EvolutionEngine
    from app.modules.git_intel.models import CommitHistory
    from app.modules.graph.service import GraphService
    from app.modules.risk.engine import RiskEngine
    from app.modules.static_analysis.models import AnalysisResult

    graph = GraphService().build(AnalysisResult())
    evolution = EvolutionEngine().analyze(CommitHistory())
    assessment = RiskEngine().assess(graph, evolution, history=CommitHistory())
    assert assessment.findings == ()
    assert assessment.analyzed_files == 0
