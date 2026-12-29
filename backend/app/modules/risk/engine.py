"""Deterministic, explainable risk indicators grounded in graph and evolution evidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from math import ceil

from pydantic import BaseModel, Field

from app.core.redaction import redact_secrets
from app.modules.evolution.models import EvolutionAnalysis, EvolutionSummary
from app.modules.git_intel.models import CommitDetail, CommitHistory, FileChangeKind
from app.modules.graph.models import EdgeKind
from app.modules.graph.service import GraphAnalysis
from app.modules.risk.models import (
    EvidenceItem,
    RiskAssessment,
    RiskCategory,
    RiskFinding,
    RiskSeverity,
)

FORMULA_VERSION = "1.0.0"
_GLOBAL_LIMITATIONS = (
    "Heuristic deterministic indicator; it is not a probability of failure or a defect prediction.",
)


class RiskThresholds(BaseModel):
    churn_percentile: float = Field(default=0.95, gt=0, le=1)
    min_churn_reference: float = Field(default=50.0, gt=0)
    complexity_onset: int = Field(default=10, ge=1)
    complexity_scale: float = Field(default=20.0, gt=0)
    fan_in_reference: float = Field(default=10.0, gt=0)
    min_fan_in_for_amplification: int = Field(default=3, ge=1)
    min_changes_for_concentration: int = Field(default=3, ge=1)
    min_co_change_count: int = Field(default=3, ge=1)
    min_co_change_confidence: float = Field(default=0.6, ge=0, le=1)
    medium: float = Field(default=0.45, gt=0, le=1)
    high: float = Field(default=0.60, gt=0, le=1)
    critical: float = Field(default=0.75, gt=0, le=1)
    max_findings: int = Field(default=50, ge=1)


@dataclass
class _Context:
    graph: GraphAnalysis
    evolution: EvolutionAnalysis
    thresholds: RiskThresholds
    history: CommitHistory | None
    warnings: list[str]
    alias_to_canonical: dict[str, str] = field(default_factory=dict)
    file_commits: dict[str, list[CommitDetail]] = field(default_factory=dict)
    churn_reference: float = 50.0
    quality_cap: float = 1.0


def _severity(score: float, t: RiskThresholds) -> RiskSeverity:
    if score >= t.critical:
        return RiskSeverity.CRITICAL
    if score >= t.high:
        return RiskSeverity.HIGH
    if score >= t.medium:
        return RiskSeverity.MEDIUM
    return RiskSeverity.LOW


def _percentile(values: list[float], quantile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = min(len(ordered) - 1, max(0, ceil(quantile * len(ordered)) - 1))
    return ordered[rank]


class RiskEngine:
    """Produce reproducible deterministic findings with full evidence and formulas."""

    def __init__(self, thresholds: RiskThresholds | None = None) -> None:
        self._t = thresholds or RiskThresholds()

    def assess(
        self,
        graph: GraphAnalysis,
        evolution: EvolutionAnalysis,
        *,
        history: CommitHistory | None = None,
        commit_sha: str | None = None,
    ) -> RiskAssessment:
        warnings = [
            *evolution.summary.warnings,
            *graph.file_graph.warnings,
            *graph.package_graph.warnings,
        ]
        if history is not None:
            warnings.extend(history.warnings)
            if history.truncated and not any("truncated" in w.lower() for w in warnings):
                warnings.append("Commit history was truncated; evidence is incomplete.")
        quality_cap = (
            0.6
            if any("shallow" in w.lower() or "truncated" in w.lower() for w in warnings)
            else 1.0
        )

        context = _Context(
            graph=graph,
            evolution=evolution,
            thresholds=self._t,
            history=history,
            warnings=warnings,
            alias_to_canonical=self._build_alias_map(evolution),
            quality_cap=quality_cap,
        )
        context.file_commits = self._index_commits(context)
        churn_values = [float(item.churn) for item in evolution.files]
        context.churn_reference = max(
            self._t.min_churn_reference,
            _percentile(churn_values, self._t.churn_percentile),
        )

        findings: list[RiskFinding] = []
        findings.extend(self._hotspots(context))
        findings.extend(self._change_amplification(context))
        findings.extend(self._complexity(context))
        findings.extend(self._contributor_concentration(context))
        findings.extend(self._structural_cycles(context))
        findings.extend(self._package_cycles(context))
        findings.extend(self._temporal_coupling(context))

        # Deterministic dedupe by (category, target), keeping the strongest score.
        deduped: dict[tuple[str, str], RiskFinding] = {}
        for finding in sorted(findings, key=lambda f: (-f.score, f.category.value, f.target)):
            key = (finding.category.value, finding.target)
            if key not in deduped:
                deduped[key] = finding

        ordered = sorted(
            deduped.values(),
            key=lambda f: (-f.score, -f.evidence_completeness, f.category.value, f.target),
        )
        if len(ordered) > self._t.max_findings:
            warnings.append(
                f"Finding limit ({self._t.max_findings}) reached; "
                "lower-scored findings were omitted."
            )
            ordered = ordered[: self._t.max_findings]

        first, last = self._evidence_window(evolution.summary)
        return RiskAssessment(
            commit_sha=commit_sha,
            formula_version=FORMULA_VERSION,
            findings=tuple(ordered),
            analyzed_files=len(graph.file_graph.file_to_package),
            history_commits=evolution.summary.total_commits,
            evidence_window=(first, last),
            warnings=tuple(warnings),
        )

    @staticmethod
    def _build_alias_map(evolution: EvolutionAnalysis) -> dict[str, str]:
        aliases: dict[str, str] = {}
        for item in evolution.files:
            for alias in item.aliases:
                aliases[alias] = item.canonical_path
            aliases[item.canonical_path] = item.canonical_path
        return aliases

    def _index_commits(self, context: _Context) -> dict[str, list[CommitDetail]]:
        if context.history is None:
            return {}
        indexed: dict[str, list[CommitDetail]] = {}
        for detail in sorted(
            context.history.commits,
            key=lambda item: (item.commit.author_date, item.commit.sha),
            reverse=True,
        ):
            touched: set[str] = set()
            for change in detail.changes:
                raw = (
                    change.old_path
                    if change.kind == FileChangeKind.DELETED and change.old_path
                    else change.path
                )
                canonical = context.alias_to_canonical.get(raw, raw)
                touched.add(canonical)
            for path in touched:
                indexed.setdefault(path, []).append(detail)
        return indexed

    @staticmethod
    def _evidence_window(summary: EvolutionSummary) -> tuple[datetime | None, datetime | None]:
        return (summary.first_commit_date, summary.last_commit_date)

    def _commit_evidence(
        self, context: _Context, path: str, limit: int = 3
    ) -> tuple[EvidenceItem, ...]:
        details = context.file_commits.get(path, [])
        if not details:
            return ()
        chosen = details[:limit]
        first = details[-1]
        if first not in chosen:
            chosen = [*chosen, first]
        items: list[EvidenceItem] = []
        for detail in chosen:
            matching = [
                change
                for change in detail.changes
                if context.alias_to_canonical.get(
                    change.old_path
                    if change.kind == FileChangeKind.DELETED and change.old_path
                    else change.path,
                    change.path,
                )
                == path
            ]
            summary = ", ".join(
                f"{change.kind.value} +{0 if change.is_binary else change.insertions}"
                f"/-{0 if change.is_binary else change.deletions}"
                for change in matching
            )
            items.append(
                EvidenceItem(
                    kind="commit",
                    reference=detail.commit.sha[:12],
                    detail=f"{redact_secrets(detail.commit.message.strip())} [{summary}]",
                    date=detail.commit.author_date,
                )
            )
        return tuple(items)

    def _completeness(
        self, context: _Context, evidence: tuple[EvidenceItem, ...]
    ) -> tuple[float, float]:
        commits = context.evolution.summary.total_commits
        history_coverage = min(1.0, commits / 20.0)
        graph_files = len(context.graph.file_graph.file_to_package)
        analyzed = context.evolution.summary.files_tracked
        graph_coverage = min(
            1.0,
            sum(
                1
                for item in context.evolution.files
                if item.canonical_path in context.graph.file_graph.file_to_package
            )
            / max(1, graph_files, analyzed),
        )
        evidence_strength = min(1.0, len(evidence) / 3.0)
        completeness = round(
            0.4 * history_coverage + 0.3 * graph_coverage + 0.3 * evidence_strength, 3
        )
        confidence = round(min(1.0, 0.45 + 0.55 * completeness) * context.quality_cap, 3)
        return completeness, confidence

    def _finding(
        self,
        context: _Context,
        *,
        category: RiskCategory,
        target: str,
        score: float,
        formula: str,
        assumptions: tuple[str, ...],
        metrics: dict[str, float | int | str],
        evidence: tuple[EvidenceItem, ...] | list[EvidenceItem],
        explanation: str,
        suggested_investigation: str,
        limitations: tuple[str, ...] = (),
    ) -> RiskFinding:
        evidence = tuple(evidence)
        score = round(min(1.0, max(0.0, score)), 4)
        completeness, confidence = self._completeness(context, evidence)
        finding_id = f"{FORMULA_VERSION}:{category.value}:{target}"
        quality_limitations = (
            ("History is shallow or truncated; evidence is incomplete and confidence is capped.",)
            if context.quality_cap < 1.0
            else ()
        )
        return RiskFinding(
            id=finding_id,
            category=category,
            severity=_severity(score, self._t),
            target=target,
            score=score,
            formula_version=FORMULA_VERSION,
            formula=formula,
            assumptions=assumptions,
            metrics=metrics,
            evidence=evidence,
            explanation=explanation,
            suggested_investigation=suggested_investigation,
            confidence=confidence,
            evidence_completeness=completeness,
            limitations=(*_GLOBAL_LIMITATIONS, *quality_limitations, *limitations),
        )

    def _churn_norm(self, context: _Context, churn: float) -> float:
        return min(churn / context.churn_reference, 1.0)

    def _complexity_norm(self, complexity: int) -> float:
        return min(max(0, complexity - self._t.complexity_onset) / self._t.complexity_scale, 1.0)

    def _hotspots(self, context: _Context) -> list[RiskFinding]:
        findings: list[RiskFinding] = []
        graph_files = {
            node.id: node for node in context.graph.file_graph.nodes if node.kind.value == "file"
        }
        for item in context.evolution.files:
            node = graph_files.get(item.canonical_path)
            if node is None or node.complexity is None or item.churn == 0:
                continue
            churn_norm = self._churn_norm(context, item.churn)
            complexity_norm = self._complexity_norm(node.complexity.cyclomatic)
            score = 0.6 * churn_norm + 0.4 * complexity_norm
            if score < self._t.medium:
                continue
            evidence = self._commit_evidence(context, item.canonical_path)
            findings.append(
                self._finding(
                    context,
                    category=RiskCategory.HOTSPOT,
                    target=item.canonical_path,
                    score=score,
                    formula=(
                        "hotspot = 0.6 * min(churn / churn_ref, 1) + 0.4 * "
                        "min(max(0, cyclomatic - complexity_onset) / complexity_scale, 1)"
                    ),
                    assumptions=(
                        "churn = insertions + deletions over analyzed history (binary excluded)",
                        f"churn_ref = max(min_churn_reference, "
                        f"{int(self._t.churn_percentile * 100)}th percentile of file churn)",
                        "file-level maximum function complexity represents "
                        "file reasoning difficulty",
                    ),
                    metrics={
                        "churn": item.churn,
                        "churn_norm": round(churn_norm, 4),
                        "cyclomatic": node.complexity.cyclomatic,
                        "complexity_norm": round(complexity_norm, 4),
                        "change_count": item.change_count,
                        "churn_reference": round(context.churn_reference, 2),
                    },
                    evidence=evidence,
                    explanation=(
                        f"{item.canonical_path} accumulated {item.churn} changed lines across "
                        f"{item.change_count} commits and has cyclomatic complexity "
                        f"{node.complexity.cyclomatic}, combining high change pressure with "
                        "elevated structural complexity."
                    ),
                    suggested_investigation=(
                        "Inspect the recent commits listed in evidence; look for "
                        "unrelated concerns "
                        "mixed in one module, and consider extracting stable boundaries or adding "
                        "focused regression tests before refactoring."
                    ),
                )
            )
        return findings

    def _change_amplification(self, context: _Context) -> list[RiskFinding]:
        findings: list[RiskFinding] = []
        file_metrics = context.graph.file_graph.metrics
        if file_metrics is None:
            return findings
        evolution_by_path = {item.canonical_path: item for item in context.evolution.files}
        importers: dict[str, list[str]] = {}
        for edge in context.graph.file_graph.edges:
            if edge.kind == EdgeKind.IMPORTS:
                importers.setdefault(edge.target, []).append(edge.source)

        for node_id, metrics in file_metrics.nodes.items():
            item = evolution_by_path.get(node_id)
            if item is None or metrics.fan_in < self._t.min_fan_in_for_amplification:
                continue
            fan_in_norm = min(metrics.fan_in / self._t.fan_in_reference, 1.0)
            churn_norm = self._churn_norm(context, item.churn)
            score = 0.55 * fan_in_norm + 0.45 * churn_norm
            if score < self._t.medium or churn_norm < 0.3:
                continue
            evidence = [
                EvidenceItem(
                    kind="importers",
                    reference=", ".join(sorted(importers.get(node_id, []))[:5]),
                    detail=f"{metrics.fan_in} distinct importing file(s)",
                ),
                *self._commit_evidence(context, node_id, limit=2),
            ]
            findings.append(
                self._finding(
                    context,
                    category=RiskCategory.CHANGE_AMPLIFICATION,
                    target=node_id,
                    score=score,
                    formula=(
                        "change_amplification = 0.55 * min(fan_in / fan_in_reference, 1) + "
                        "0.45 * min(churn / churn_ref, 1); requires fan_in >= min_fan_in and "
                        "churn_norm >= 0.3"
                    ),
                    assumptions=(
                        "fan_in counts confirmed/inferred static import edges targeting this file",
                        "high fan-in combined with frequent changes increases ripple-effect risk",
                    ),
                    metrics={
                        "fan_in": metrics.fan_in,
                        "fan_in_norm": round(fan_in_norm, 4),
                        "churn": item.churn,
                        "churn_norm": round(churn_norm, 4),
                        "instability": round(metrics.instability, 4),
                    },
                    evidence=evidence,
                    explanation=(
                        f"{node_id} is imported by {metrics.fan_in} file(s) while changing "
                        f"frequently ({item.change_count} commits, {item.churn} lines), so edits "
                        "can propagate to many dependents."
                    ),
                    suggested_investigation=(
                        "Review the importing files for tight coupling, check interface stability, "
                        "and run dependent test suites before changing this module."
                    ),
                    limitations=(
                        "Static imports do not capture runtime dependency injection or reflection.",
                    ),
                )
            )
        return findings

    def _complexity(self, context: _Context) -> list[RiskFinding]:
        findings: list[RiskFinding] = []
        for node in context.graph.file_graph.nodes:
            if node.kind.value != "file" or node.complexity is None:
                continue
            complexity = node.complexity.cyclomatic
            if complexity <= self._t.complexity_onset * 2:
                continue
            norm = self._complexity_norm(complexity)
            evidence = (
                EvidenceItem(
                    kind="metric",
                    reference=node.id,
                    detail=(
                        f"max function complexity {complexity}, mean "
                        f"{node.complexity.mean_function_complexity}, "
                        f"{node.complexity.function_count} function(s)"
                    ),
                ),
                *self._commit_evidence(context, node.id, limit=2),
            )
            findings.append(
                self._finding(
                    context,
                    category=RiskCategory.COMPLEXITY,
                    target=node.id,
                    score=norm,
                    formula=(
                        "complexity = min(max(0, cyclomatic - complexity_onset) / "
                        "complexity_scale, 1)"
                    ),
                    assumptions=(
                        "file complexity is the maximum McCabe complexity of its functions/methods",
                        f"complexity_onset={self._t.complexity_onset}, "
                        f"complexity_scale={self._t.complexity_scale}",
                    ),
                    metrics={
                        "cyclomatic": complexity,
                        "max_function_complexity": node.complexity.max_function_complexity
                        or complexity,
                        "mean_function_complexity": node.complexity.mean_function_complexity or 0.0,
                        "function_count": node.complexity.function_count,
                        "sloc": node.complexity.sloc,
                    },
                    evidence=evidence,
                    explanation=(
                        f"{node.id} contains a control-flow path with cyclomatic complexity "
                        f"{complexity}, exceeding the "
                        f"{self._t.complexity_onset * 2} review threshold."
                    ),
                    suggested_investigation=(
                        "Identify the highest-complexity function, map its branches to test cases, "
                        "and simplify conditional logic via early returns or decomposition."
                    ),
                    limitations=(
                        "Cyclomatic complexity measures control flow, not semantic difficulty.",
                    ),
                )
            )
        return findings

    def _contributor_concentration(self, context: _Context) -> list[RiskFinding]:
        findings: list[RiskFinding] = []
        file_metrics = context.graph.file_graph.metrics
        for item in context.evolution.files:
            if (
                item.unique_contributors > 1
                or item.change_count < self._t.min_changes_for_concentration
                or item.churn == 0
            ):
                continue
            fan_in = (
                file_metrics.nodes[item.canonical_path].fan_in
                if (file_metrics is not None and item.canonical_path in file_metrics.nodes)
                else 0
            )
            concentration = 1.0 - 1.0 / item.unique_contributors
            score = 0.6 * concentration + 0.4 * self._churn_norm(context, item.churn)
            evidence = [
                EvidenceItem(
                    kind="contributor",
                    reference=item.contributor_emails[0] if item.contributor_emails else "unknown",
                    detail=f"sole author of {item.change_count} commit(s) on {item.canonical_path}",
                    date=item.last_commit_date,
                ),
                *self._commit_evidence(context, item.canonical_path, limit=2),
            ]
            findings.append(
                self._finding(
                    context,
                    category=RiskCategory.CONTRIBUTOR_CONCENTRATION,
                    target=item.canonical_path,
                    score=score,
                    formula=(
                        "concentration = 0.6 * (1 - 1 / unique_contributors) + "
                        "0.4 * min(churn / churn_ref, 1); requires unique_contributors = 1"
                    ),
                    assumptions=(
                        "contributors are identified by normalized author email",
                        "single-author ownership is a knowledge-concentration signal, "
                        "not a defect signal",
                    ),
                    metrics={
                        "unique_contributors": item.unique_contributors,
                        "change_count": item.change_count,
                        "churn": item.churn,
                        "fan_in": fan_in,
                    },
                    evidence=evidence,
                    explanation=(
                        f"All {item.change_count} recorded changes to {item.canonical_path} come "
                        "from one author, concentrating implicit design knowledge."
                    ),
                    suggested_investigation=(
                        "Request a design walkthrough or paired review of this module and document "
                        "its invariants before ownership changes."
                    ),
                    limitations=(
                        "Author email is an imperfect identity proxy; pair programming "
                        "and reviews are invisible.",
                    ),
                )
            )
        return findings

    def _structural_cycles(self, context: _Context) -> list[RiskFinding]:
        file_metrics = context.graph.file_graph.metrics
        if file_metrics is None:
            return []
        evolution_by_path = {item.canonical_path: item for item in context.evolution.files}
        findings: list[RiskFinding] = []
        for cycle in file_metrics.cycles:
            if EdgeKind.IMPORTS not in cycle.edge_kinds:
                continue
            churn_values = [
                evolution_by_path[n].churn for n in cycle.nodes if n in evolution_by_path
            ]
            avg_churn = sum(churn_values) / len(churn_values) if churn_values else 0.0
            churn_norm = self._churn_norm(context, avg_churn)
            size_norm = min(cycle.size / 5.0, 1.0)
            score = 0.5 * churn_norm + 0.5 * size_norm
            target = " -> ".join(cycle.nodes)
            evidence = [
                EvidenceItem(
                    kind="cycle",
                    reference="; ".join(cycle.nodes),
                    detail=(
                        f"strongly connected component of {cycle.size} file(s) over imports edges"
                    ),
                )
            ]
            for node in cycle.nodes[:3]:
                evidence.extend(self._commit_evidence(context, node, limit=1))
            findings.append(
                self._finding(
                    context,
                    category=RiskCategory.STRUCTURAL_CYCLE,
                    target=target,
                    score=score,
                    formula=(
                        "structural_cycle = 0.5 * min(mean_cycle_churn / churn_ref, 1) "
                        "+ 0.5 * min(size / 5, 1)"
                    ),
                    assumptions=(
                        "cycle is a strongly connected component over imports edges only",
                        "import cycles complicate initialization and incremental builds",
                    ),
                    metrics={
                        "cycle_size": cycle.size,
                        "mean_churn": round(avg_churn, 2),
                        "churn_norm": round(churn_norm, 4),
                        "size_norm": round(size_norm, 4),
                    },
                    evidence=evidence,
                    explanation=(
                        f"{cycle.size} files form an import cycle with mean churn {avg_churn:.0f} "
                        "lines, making isolated reuse and safe initialization harder."
                    ),
                    suggested_investigation=(
                        "Trace the import edges around the cycle, extract shared abstractions into "
                        "a lower-level module, or invert one dependency via an interface."
                    ),
                    limitations=("Containment and co-change edges are excluded from this cycle.",),
                )
            )
        return findings

    def _package_cycles(self, context: _Context) -> list[RiskFinding]:
        package_metrics = context.graph.package_graph.metrics
        if package_metrics is None:
            return []
        findings: list[RiskFinding] = []
        for cycle in package_metrics.cycles:
            if EdgeKind.DEPENDS_ON not in cycle.edge_kinds:
                continue
            target = " <-> ".join(cycle.nodes)
            score = min(0.4 + 0.15 * cycle.size, 1.0)
            evidence = (
                EvidenceItem(
                    kind="cycle",
                    reference="; ".join(cycle.nodes),
                    detail=(
                        "package strongly connected component over depends_on edges "
                        f"(size {cycle.size})"
                    ),
                ),
            )
            findings.append(
                self._finding(
                    context,
                    category=RiskCategory.PACKAGE_CYCLE,
                    target=target,
                    score=score,
                    formula="package_cycle = min(0.4 + 0.15 * package_cycle_size, 1)",
                    assumptions=(
                        "package dependencies are aggregated from file-level imports",
                        "package cycles indicate violated layering between directories",
                    ),
                    metrics={"package_cycle_size": cycle.size},
                    evidence=evidence,
                    explanation=(
                        f"{cycle.size} packages form a cyclic dependency via aggregated imports, "
                        "which prevents clean layered builds and independent evolution."
                    ),
                    suggested_investigation=(
                        "Inspect the aggregated depends_on edge weights to find the heaviest "
                        "cross-package imports and break the cycle at the weakest boundary."
                    ),
                    limitations=("Package boundaries are derived from directory paths.",),
                )
            )
        return findings

    def _temporal_coupling(self, context: _Context) -> list[RiskFinding]:
        evolution_by_path = {item.canonical_path: item for item in context.evolution.files}
        findings: list[RiskFinding] = []
        for edge in context.evolution.co_changes:
            if (
                edge.co_change_count < self._t.min_co_change_count
                or edge.confidence < self._t.min_co_change_confidence
            ):
                continue
            item_a = evolution_by_path.get(edge.source)
            item_b = evolution_by_path.get(edge.target)
            if item_a is None or item_b is None:
                continue
            max_churn_norm = self._churn_norm(context, max(item_a.churn, item_b.churn))
            score = 0.5 * edge.confidence + 0.5 * max_churn_norm
            if score < self._t.medium:
                continue
            shared = {
                detail.commit.sha
                for detail in context.file_commits.get(edge.source, [])
                if detail.commit.sha
                in {d.commit.sha for d in context.file_commits.get(edge.target, [])}
            }
            evidence = [
                EvidenceItem(
                    kind="co_change",
                    reference=f"{edge.source} | {edge.target}",
                    detail=(
                        f"{edge.co_change_count} co-changing commit(s), confidence "
                        f"{edge.confidence:.2f}, Jaccard {edge.jaccard:.2f}; "
                        f"{len(shared)} overlapping indexed commit(s)"
                    ),
                ),
                EvidenceItem(
                    kind="commit_range",
                    reference=f"{edge.first_commit_sha[:12]}..{edge.last_commit_sha[:12]}",
                    detail="observed co-change window",
                ),
            ]
            findings.append(
                self._finding(
                    context,
                    category=RiskCategory.TEMPORAL_COUPLING,
                    target=f"{edge.source} | {edge.target}",
                    score=score,
                    formula=(
                        "temporal_coupling = 0.5 * confidence + 0.5 * "
                        "max(churn_norm(a), churn_norm(b)); confidence = "
                        "co_change_count / min(changes(a), changes(b))"
                    ),
                    assumptions=(
                        "co-change equals co-occurrence in first-parent commit diffs",
                        "repeated co-change suggests hidden coupling, not proven causality",
                    ),
                    metrics={
                        "co_change_count": edge.co_change_count,
                        "confidence": round(edge.confidence, 4),
                        "jaccard": round(edge.jaccard, 4),
                        "churn_a": item_a.churn,
                        "churn_b": item_b.churn,
                        "shared_commit_count": len(shared),
                    },
                    evidence=evidence,
                    explanation=(
                        f"{edge.source} and {edge.target} changed together in "
                        f"{edge.co_change_count} commits (confidence {edge.confidence:.2f}), "
                        "suggesting an implicit dependency not visible in static imports."
                    ),
                    suggested_investigation=(
                        "Compare the shared commit diffs for coordinated edits; "
                        "check for duplicated "
                        "constants or contracts, and consider making the dependency explicit."
                    ),
                    limitations=(
                        "Temporal co-occurrence may reflect shared upstream causes "
                        "rather than direct coupling.",
                    ),
                )
            )
        return findings
