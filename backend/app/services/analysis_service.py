"""End-to-end analysis orchestration: Git -> static/graph/evolution -> risk/ML -> persistence."""

from __future__ import annotations

import logging
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.redaction import redact_secrets
from app.db.base import utc_now
from app.db.models import (
    AnalysisRunRow,
    ArtifactRow,
    CoChangeRow,
    CommitRow,
    FileChangeRow,
    FileMetricRow,
    MlExperimentRow,
    MlPredictionRow,
    RepositoryRow,
    RiskFindingRow,
)
from app.db.session import DatabaseSession
from app.modules.evolution.engine import EvolutionEngine
from app.modules.evolution.models import EvolutionAnalysis
from app.modules.explanation.engine import ExplanationEngine
from app.modules.git_intel.git_repository import GitRepository
from app.modules.git_intel.models import CommitHistory, RepositoryInspection, RepositorySource
from app.modules.git_intel.service import GitIntelligenceService
from app.modules.graph.serialization import to_cytoscape, to_json_dict
from app.modules.graph.service import GraphAnalysis, GraphService
from app.modules.ml.models import MLExperiment, WindowSpec
from app.modules.ml.service import PredictiveMLService
from app.modules.reporting.models import CodeDNAReport
from app.modules.reporting.service import ReportService
from app.modules.risk.engine import RiskEngine
from app.modules.risk.models import RiskAssessment
from app.modules.static_analysis.analyzer import StaticAnalysisService
from app.services.artifact_store import ArtifactRecord, ArtifactStore

logger = logging.getLogger(__name__)


class AnalysisService:
    """Coordinate a complete, reproducible repository analysis and persist its artifacts."""

    def __init__(
        self,
        settings: Settings,
        database: DatabaseSession | None = None,
        *,
        window: WindowSpec | None = None,
    ) -> None:
        self._settings = settings
        self._database = database or DatabaseSession(settings)
        self._window = window or WindowSpec()
        self._git = GitIntelligenceService(settings)
        self._static = StaticAnalysisService()
        self._graph = GraphService()
        self._evolution = EvolutionEngine(max_files_per_commit=settings.max_files_per_snapshot)
        self._risk = RiskEngine()
        self._ml = PredictiveMLService()
        self._explanations = ExplanationEngine()
        self._reports = ReportService(self._explanations)
        self._artifacts = ArtifactStore(settings)

    @property
    def database(self) -> DatabaseSession:
        return self._database

    def start_analysis(
        self,
        source: RepositorySource,
        *,
        branch: str | None = None,
        dispatch: bool | None = None,
    ) -> AnalysisRunRow:
        """Validate a source, persist metadata, and start a queued or synchronous run."""
        use_celery = self._settings.analysis_mode == "celery" if dispatch is None else dispatch
        with self._git.open_repository(source) as repository:
            inspection = repository.inspect()
            if not inspection.head_sha:
                raise ValueError("Repository has no HEAD commit to analyze")

            with self._database.session() as db:
                repo_row = self._upsert_repository(db, source, inspection)
                run_row = AnalysisRunRow(
                    id=str(uuid4()),
                    repository_id=repo_row.id,
                    commit_sha=inspection.head_sha,
                    status="queued" if use_celery else "running",
                    started_at=utc_now(),
                    warnings=[redact_secrets(w) for w in inspection.warnings],
                    summary={},
                )
                db.add(run_row)
                db.flush()
                run_id = run_row.id
                repo_id = repo_row.id

            if use_celery:
                from app.worker.tasks import run_analysis_task

                run_analysis_task.delay(run_id)
                return self.get_run(run_id)

            self._execute(repo_id, run_id, repository, branch=branch)
            return self.get_run(run_id)

    def run_analysis(self, run_id: str, *, branch: str | None = None) -> AnalysisRunRow:
        """Execute a recorded run (called synchronously or by a Celery worker)."""
        with self._database.session() as db:
            run_row = db.get(AnalysisRunRow, run_id)
            if run_row is None:
                raise LookupError(f"Unknown analysis run: {run_id}")
            repo_row = db.get(RepositoryRow, run_row.repository_id)
            if repo_row is None:
                raise LookupError(f"Unknown repository for run: {run_id}")
            source = RepositorySource(
                kind=repo_row.source_kind, value=repo_row.source_value, branch=branch
            )
            repo_id = repo_row.id
            pinned_sha = run_row.commit_sha
            run_row.status = "running"
            run_row.started_at = utc_now()
            run_row.error_message = None

        with self._git.open_repository(source) as repository:
            self._execute(repo_id, run_id, repository, branch=branch, commit_sha=pinned_sha)
        return self.get_run(run_id)

    def get_run(self, run_id: str) -> AnalysisRunRow:
        with self._database.session() as db:
            row = db.get(AnalysisRunRow, run_id)
            if row is None:
                raise LookupError(f"Unknown analysis run: {run_id}")
            return row

    @staticmethod
    def _upsert_repository(
        db: Session, source: RepositorySource, inspection: RepositoryInspection
    ) -> RepositoryRow:
        existing = db.execute(
            select(RepositoryRow).where(
                RepositoryRow.source_kind == source.kind,
                RepositoryRow.source_value == source.value,
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.head_sha = inspection.head_sha
            existing.name = redact_secrets(inspection.source_label)
            existing.default_branch = inspection.default_branch
            existing.is_shallow = inspection.is_shallow
            existing.updated_at = utc_now()
            return existing
        row = RepositoryRow(
            id=str(uuid4()),
            name=redact_secrets(inspection.source_label),
            source_kind=source.kind,
            source_value=source.value,
            default_branch=inspection.default_branch,
            head_sha=inspection.head_sha,
            is_shallow=inspection.is_shallow,
        )
        db.add(row)
        db.flush()
        return row

    def _execute(
        self,
        repo_id: str,
        run_id: str,
        repository: GitRepository,
        *,
        branch: str | None = None,
        commit_sha: str | None = None,
    ) -> None:
        try:
            history = self._git.extract_history(repository, branch=branch, stop_at=commit_sha)
            head_sha = commit_sha or repository.inspect().head_sha
            if not head_sha:
                raise ValueError("Repository HEAD commit is unavailable")

            evolution = self._evolution.analyze(history)
            snapshots = list(self._evolution.iter_snapshots(history))
            head_snapshot = self._evolution.head_snapshot(history)

            analysis = self._static.analyze_repository(
                repository,
                head_sha,
                max_files=self._settings.max_files_per_snapshot,
            )
            graph = self._graph.build(analysis, commit_sha=head_sha)
            assessment = self._risk.assess(graph, evolution, history=history, commit_sha=head_sha)
            experiment = self._ml.run(snapshots, head_snapshot, window=self._window)
            report = self._reports.build(
                run_id=run_id,
                repository=inspection_label(repository),
                assessment=assessment,
                experiment=experiment,
            )
            self._persist(
                repo_id=repo_id,
                run_id=run_id,
                head_sha=head_sha,
                history=history,
                graph=graph,
                evolution=evolution,
                assessment=assessment,
                experiment=experiment,
                report=report,
            )
            logger.info(
                "analysis_run_succeeded",
                extra={
                    "analysis_run_id": run_id,
                    "repository_id": repo_id,
                    "commit_sha": head_sha,
                },
            )
        except Exception as exc:
            logger.exception(
                "analysis_run_failed",
                extra={"analysis_run_id": run_id, "repository_id": repo_id},
            )
            message = redact_secrets(f"{type(exc).__name__}: {exc}")[:1000]
            with self._database.session() as db:
                run_row = db.get(AnalysisRunRow, run_id)
                if run_row is not None:
                    run_row.status = "failed"
                    run_row.error_message = message
                    run_row.finished_at = utc_now()

    def _persist(
        self,
        *,
        repo_id: str,
        run_id: str,
        head_sha: str,
        history: CommitHistory,
        graph: GraphAnalysis,
        evolution: EvolutionAnalysis,
        assessment: RiskAssessment,
        experiment: MLExperiment,
        report: CodeDNAReport,
    ) -> None:
        artifact_records = self._store_artifacts(run_id, graph, report)
        warnings = [redact_secrets(w) for w in dict.fromkeys(report.warnings)]
        summary: dict[str, object] = {
            "commits": len(history.commits),
            "tracked_files": evolution.summary.files_tracked,
            "active_files": evolution.summary.active_files,
            "renames_resolved": evolution.summary.renames_resolved,
            "co_change_pairs": evolution.summary.co_change_pairs,
            "graph_nodes": len(graph.file_graph.nodes),
            "graph_edges": len(graph.file_graph.edges),
            "findings": len(assessment.findings),
            "ml_status": experiment.status.value,
            "predictions": len(experiment.predictions),
            "artifacts": len(artifact_records),
            "evidence_window": [
                evolution.summary.first_commit_date.isoformat()
                if evolution.summary.first_commit_date
                else None,
                evolution.summary.last_commit_date.isoformat()
                if evolution.summary.last_commit_date
                else None,
            ],
        }

        with self._database.session() as db:
            self._persist_commits(db, repo_id, history)
            run_row = db.get(AnalysisRunRow, run_id)
            if run_row is None:
                raise LookupError(f"Unknown analysis run: {run_id}")
            run_row.status = "succeeded"
            run_row.finished_at = utc_now()
            run_row.commit_sha = head_sha
            run_row.warnings = warnings
            run_row.summary = summary

            self._persist_file_metrics(db, run_id, graph, evolution)
            self._persist_co_changes(db, run_id, evolution)
            self._persist_risk_findings(db, run_id, assessment)
            self._persist_ml_experiment(db, run_id, experiment)
            for record in artifact_records:
                db.add(
                    ArtifactRow(
                        id=str(uuid4()),
                        analysis_run_id=run_id,
                        kind=record.kind,
                        relative_path=record.relative_path,
                        checksum_sha256=record.checksum_sha256,
                        size_bytes=record.size_bytes,
                        media_type=record.media_type,
                    )
                )

    def _store_artifacts(
        self, run_id: str, graph: GraphAnalysis, report: CodeDNAReport
    ) -> list[ArtifactRecord]:
        records = [
            self._artifacts.store_json(run_id, "file_graph", to_json_dict(graph.file_graph)),
            self._artifacts.store_json(run_id, "package_graph", to_json_dict(graph.package_graph)),
            self._artifacts.store_json(
                run_id, "file_graph_cytoscape", to_cytoscape(graph.file_graph)
            ),
            self._artifacts.store_json(
                run_id, "package_graph_cytoscape", to_cytoscape(graph.package_graph)
            ),
            self._artifacts.store_bytes(
                run_id,
                "report_json",
                self._reports.to_json(report).encode("utf-8"),
                media_type="application/json",
            ),
            self._artifacts.store_bytes(
                run_id, "report_pdf", self._reports.to_pdf(report), media_type="application/pdf"
            ),
        ]
        return records

    @staticmethod
    def _persist_commits(db: Session, repo_id: str, history: CommitHistory) -> None:
        known = set(
            db.scalars(select(CommitRow.sha).where(CommitRow.repository_id == repo_id)).all()
        )
        for detail in history.commits:
            info = detail.commit
            if info.sha in known:
                continue
            row = CommitRow(
                id=str(uuid4()),
                repository_id=repo_id,
                sha=info.sha,
                parents=list(info.parents),
                author_name=redact_secrets(info.author_name),
                author_email=info.author_email,
                author_date=info.author_date,
                committer_name=redact_secrets(info.committer_name),
                committer_email=info.committer_email,
                committer_date=info.commit_date,
                message=redact_secrets(info.message),
                is_merge=info.is_merge,
            )
            for change in detail.changes:
                row.changes.append(
                    FileChangeRow(
                        id=str(uuid4()),
                        path=change.path,
                        old_path=change.old_path,
                        kind=change.kind.value,
                        insertions=change.insertions,
                        deletions=change.deletions,
                        is_binary=change.is_binary,
                    )
                )
            db.add(row)
            known.add(info.sha)

    @staticmethod
    def _persist_file_metrics(
        db: Session,
        run_id: str,
        graph: GraphAnalysis,
        evolution: EvolutionAnalysis,
    ) -> None:
        file_metrics = graph.file_graph.metrics
        churn_by_path = {item.canonical_path: item for item in evolution.files}
        for node in graph.file_graph.nodes:
            if node.kind.value != "file":
                continue
            item = churn_by_path.get(node.id)
            node_metric = file_metrics.nodes.get(node.id) if file_metrics else None
            db.add(
                FileMetricRow(
                    id=str(uuid4()),
                    analysis_run_id=run_id,
                    path=node.id,
                    change_count=item.change_count if item else 0,
                    insertions=item.insertions if item else 0,
                    deletions=item.deletions if item else 0,
                    churn=item.churn if item else 0,
                    unique_contributors=item.unique_contributors if item else 0,
                    is_alive=item.is_alive if item else True,
                    complexity=node.complexity.cyclomatic if node.complexity else None,
                    function_count=node.complexity.function_count if node.complexity else None,
                    sloc=node.complexity.sloc if node.complexity else None,
                    fan_in=node_metric.fan_in if node_metric else 0,
                    fan_out=node_metric.fan_out if node_metric else 0,
                    aliases=list(item.aliases) if item else [],
                )
            )

    @staticmethod
    def _persist_co_changes(db: Session, run_id: str, evolution: EvolutionAnalysis) -> None:
        for edge in evolution.co_changes:
            db.add(
                CoChangeRow(
                    id=str(uuid4()),
                    analysis_run_id=run_id,
                    source=edge.source,
                    target=edge.target,
                    co_change_count=edge.co_change_count,
                    jaccard=edge.jaccard,
                    confidence=edge.confidence,
                    first_commit_sha=edge.first_commit_sha,
                    last_commit_sha=edge.last_commit_sha,
                )
            )

    @staticmethod
    def _persist_risk_findings(db: Session, run_id: str, assessment: RiskAssessment) -> None:
        for finding in assessment.findings:
            db.add(
                RiskFindingRow(
                    id=str(uuid4()),
                    analysis_run_id=run_id,
                    finding_id=finding.id,
                    category=finding.category.value,
                    severity=finding.severity.value,
                    target=finding.target,
                    score=finding.score,
                    formula_version=finding.formula_version,
                    formula=finding.formula,
                    assumptions=list(finding.assumptions),
                    metrics=dict(finding.metrics),
                    evidence=[
                        {
                            "kind": e.kind,
                            "reference": redact_secrets(e.reference),
                            "detail": redact_secrets(e.detail),
                            "date": e.date.isoformat() if e.date else None,
                        }
                        for e in finding.evidence
                    ],
                    explanation=redact_secrets(finding.explanation),
                    suggested_investigation=redact_secrets(finding.suggested_investigation),
                    confidence=finding.confidence,
                    evidence_completeness=finding.evidence_completeness,
                    limitations=list(finding.limitations),
                )
            )

    @staticmethod
    def _persist_ml_experiment(db: Session, run_id: str, experiment: MLExperiment) -> None:
        row = MlExperimentRow(
            id=str(uuid4()),
            analysis_run_id=run_id,
            status=experiment.status.value,
            insufficient_reason=experiment.insufficient_reason,
            ml_version=experiment.ml_version,
            selected_model=experiment.selected_model.value if experiment.selected_model else None,
            decision_threshold=experiment.decision_threshold,
            window=experiment.window.model_dump(mode="json"),
            dataset=experiment.dataset.model_dump(mode="json"),
            validation_metrics=(
                experiment.validation_metrics.model_dump(mode="json")
                if experiment.validation_metrics
                else None
            ),
            held_out_metrics=(
                experiment.held_out_metrics.model_dump(mode="json")
                if experiment.held_out_metrics
                else None
            ),
            baseline_held_out_metrics=(
                experiment.baseline_held_out_metrics.model_dump(mode="json")
                if experiment.baseline_held_out_metrics
                else None
            ),
            candidate_results=[c.model_dump(mode="json") for c in experiment.candidate_results],
            folds=[f.model_dump(mode="json") for f in experiment.folds],
            beats_baseline=experiment.beats_baseline,
            warnings=[redact_secrets(w) for w in experiment.warnings],
            limitations=list(experiment.limitations),
        )
        for prediction in experiment.predictions:
            row.predictions.append(
                MlPredictionRow(
                    id=str(uuid4()),
                    path=prediction.path,
                    probability=prediction.probability,
                    model=prediction.model.value,
                    explanation_method=prediction.explanation_method.value,
                    baseline_log_odds=prediction.baseline_log_odds,
                    feature_attributions=[
                        a.model_dump(mode="json") for a in prediction.feature_attributions
                    ],
                    limitations=list(prediction.limitations),
                )
            )
        db.add(row)


def inspection_label(repository: GitRepository) -> str:
    """Return a non-sensitive display label for a repository."""
    return redact_secrets(repository.inspect().source_label)
