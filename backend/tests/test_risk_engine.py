"""Unit tests for deterministic, evidence-backed risk indicators."""

from __future__ import annotations

from datetime import UTC, datetime

from app.modules.evolution.engine import EvolutionEngine
from app.modules.git_intel.models import (
    CommitDetail,
    CommitHistory,
    CommitInfo,
    FileChangeKind,
)
from app.modules.graph.service import GraphService
from app.modules.risk.engine import RiskEngine, RiskThresholds
from app.modules.risk.models import RiskCategory, RiskSeverity
from app.modules.static_analysis.analyzer import StaticAnalysisService
from tests.test_evolution_engine import change

SOURCES = {
    "core/engine.py": (
        "from . import helper\n"
        "from app import api\n"
        "\n"
        "def heavy(x):\n"
        + "".join(f"    if x == {i}:\n        x += 1\n" for i in range(23))
        + "    return x\n"
    ),
    "core/helper.py": "from core.engine import heavy\nvalue = 1\n",
    "app/api.py": "from core.engine import heavy\nfrom core import helper\n",
}


def history() -> CommitHistory:
    commits: list[CommitDetail] = []
    parent: tuple[str, ...] = ()
    for day in range(1, 8):
        sha = f"c{day}"
        when = datetime(2025, 1, day, 12, tzinfo=UTC)
        changes = [
            change(
                "core/engine.py",
                FileChangeKind.ADDED if day == 1 else FileChangeKind.MODIFIED,
                12,
                4,
            ),
            change(
                "core/helper.py",
                FileChangeKind.ADDED if day == 1 else FileChangeKind.MODIFIED,
                5,
                2,
            ),
        ]
        if day > 3:
            changes.append(change("app/api.py", FileChangeKind.MODIFIED, 2, 1))
        commits.append(
            CommitDetail(
                commit=CommitInfo(
                    sha=sha,
                    parents=parent,
                    author_name="alice",
                    author_email="alice@example.com",
                    author_date=when,
                    committer_name="alice",
                    committer_email="alice@example.com",
                    commit_date=when,
                    message=f"work {day}",
                    is_merge=bool(parent),
                ),
                changes=tuple(changes),
            )
        )
        parent = (sha,)
    return CommitHistory(commits=tuple(reversed(commits)))


def build_assessment(thresholds: RiskThresholds | None = None):
    graph = GraphService().build(StaticAnalysisService().analyze_sources(SOURCES), commit_sha="c7")
    evolution = EvolutionEngine().analyze(history())
    return RiskEngine(thresholds or RiskThresholds(min_fan_in_for_amplification=2)).assess(
        graph, evolution, history=history(), commit_sha="c7"
    )


def test_every_finding_is_fully_explained_and_deterministic() -> None:
    first = build_assessment()
    second = build_assessment()
    assert first == second
    assert first.formula_version == "1.0.0"
    assert first.commit_sha == "c7"
    assert first.history_commits == 7
    assert first.analyzed_files == 3
    assert first.findings

    for finding in first.findings:
        assert finding.id.startswith(f"{first.formula_version}:")
        assert finding.formula
        assert finding.assumptions
        assert finding.metrics
        assert finding.evidence
        assert finding.explanation
        assert finding.suggested_investigation
        assert finding.limitations
        assert 0 <= finding.confidence <= 1
        assert 0 <= finding.evidence_completeness <= 1
        assert 0 <= finding.score <= 1
        assert finding.severity == RiskSeverity.CRITICAL if finding.score >= 0.75 else True
        for item in finding.evidence:
            assert item.kind and item.reference and item.detail


def test_expected_categories_and_formulas_fire() -> None:
    assessment = build_assessment()
    by_category: dict[RiskCategory, list] = {}
    for finding in assessment.findings:
        by_category.setdefault(finding.category, []).append(finding)

    assert RiskCategory.HOTSPOT in by_category
    hotspot = next(f for f in by_category[RiskCategory.HOTSPOT] if f.target == "core/engine.py")
    assert hotspot.metrics["churn"] == 7 * 16
    assert hotspot.metrics["cyclomatic"] >= 23
    assert any(item.kind == "commit" for item in hotspot.evidence)

    assert RiskCategory.CHANGE_AMPLIFICATION in by_category
    assert any(f.target == "core/engine.py" for f in by_category[RiskCategory.CHANGE_AMPLIFICATION])

    assert RiskCategory.COMPLEXITY in by_category
    assert any(f.target == "core/engine.py" for f in by_category[RiskCategory.COMPLEXITY])

    assert RiskCategory.CONTRIBUTOR_CONCENTRATION in by_category
    assert any(
        f.target == "core/engine.py" for f in by_category[RiskCategory.CONTRIBUTOR_CONCENTRATION]
    )

    assert RiskCategory.STRUCTURAL_CYCLE in by_category
    assert RiskCategory.PACKAGE_CYCLE in by_category
    assert RiskCategory.TEMPORAL_COUPLING in by_category
    coupling = next(
        f
        for f in by_category[RiskCategory.TEMPORAL_COUPLING]
        if f.target == "core/engine.py | core/helper.py"
    )
    assert coupling.metrics["co_change_count"] == 7
    assert coupling.metrics["confidence"] == 1.0


def test_quality_warnings_cap_confidence() -> None:
    graph = GraphService().build(StaticAnalysisService().analyze_sources(SOURCES))
    truncated = history().model_copy(update={"truncated": True})
    assessment = RiskEngine().assess(graph, EvolutionEngine().analyze(truncated), history=truncated)
    assert assessment.warnings
    assert assessment.findings
    assert all(finding.confidence <= 0.6 for finding in assessment.findings)
    assert all(
        any("truncated" in note.lower() for note in finding.limitations)
        for finding in assessment.findings
    )


def test_finding_limit_adds_warning() -> None:
    graph = GraphService().build(StaticAnalysisService().analyze_sources(SOURCES))
    evolution = EvolutionEngine().analyze(history())
    assessment = RiskEngine(RiskThresholds(max_findings=1)).assess(
        graph, evolution, history=history()
    )
    assert len(assessment.findings) == 1
    assert any("limit" in warning.lower() for warning in assessment.warnings)
