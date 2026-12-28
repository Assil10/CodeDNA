"""Tests for experiment backtesting, honest insufficient-data reporting, and integration."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from math import log
from pathlib import Path

from app.core.config import Settings
from app.modules.evolution.engine import EvolutionEngine
from app.modules.evolution.models import EvolutionSnapshot, FileSnapshotStats
from app.modules.git_intel.models import RepositorySource
from app.modules.git_intel.service import GitIntelligenceService
from app.modules.ml.models import (
    ExperimentStatus,
    ExplanationMethod,
    ModelKind,
    WindowSpec,
)
from app.modules.ml.service import PredictiveMLService
from tests.git_helpers import init_repo, run_git, write_file


def make_signal_snapshots(n_commits: int = 75, n_files: int = 12, seed: int = 7):
    rng = random.Random(seed)
    heat = [0.85 - 0.06 * i for i in range(n_files)]
    cumulative = {
        f"mod{i:02d}.py": FileSnapshotStats(
            change_count=0,
            insertions=0,
            deletions=0,
            churn=0,
            unique_contributors=0,
            is_alive=True,
        )
        for i in range(n_files)
    }
    start = datetime(2024, 1, 1, tzinfo=UTC)
    snapshots: list[EvolutionSnapshot] = []
    for i in range(n_commits):
        changed: list[str] = []
        for path, probability in zip(cumulative, heat, strict=True):
            if rng.random() < probability:
                changed.append(path)
                prev = cumulative[path]
                cumulative[path] = FileSnapshotStats(
                    change_count=prev.change_count + 1,
                    insertions=prev.insertions + rng.randint(2, 12),
                    deletions=prev.deletions + rng.randint(0, 5),
                    churn=prev.churn,
                    unique_contributors=min(4, 1 + prev.change_count // 10),
                    is_alive=True,
                )
        snapshots.append(
            EvolutionSnapshot(
                commit_sha=f"c{i:04d}",
                commit_date=start + timedelta(days=i),
                files={
                    path: item.model_copy(update={"churn": item.insertions + item.deletions})
                    for path, item in cumulative.items()
                },
                changed_in_commit=tuple(changed),
            )
        )
    head = EvolutionSnapshot(
        commit_sha=snapshots[-1].commit_sha,
        commit_date=snapshots[-1].commit_date,
        files=snapshots[-1].files,
        changed_in_commit=(),
    )
    return snapshots, head


def test_evaluated_experiment_beats_baseline_and_explains_predictions() -> None:
    snapshots, head = make_signal_snapshots()
    experiment = PredictiveMLService().run(
        snapshots, head, candidates=(ModelKind.LOGISTIC_REGRESSION,)
    )
    assert experiment.status == ExperimentStatus.EVALUATED
    assert experiment.insufficient_reason is None
    assert experiment.selected_model == ModelKind.LOGISTIC_REGRESSION
    assert experiment.dataset.rows > 100
    assert experiment.dataset.positive_rows > 20
    assert experiment.dataset.negative_rows > 20
    assert len(experiment.folds) >= 2
    assert experiment.candidate_results
    assert experiment.held_out_metrics is not None
    assert experiment.held_out_metrics.pr_auc is not None
    assert experiment.held_out_metrics.pr_auc > 0.5
    assert experiment.baseline_held_out_metrics is not None
    assert experiment.baseline_held_out_metrics.pr_auc is not None
    assert experiment.beats_baseline is True
    assert experiment.decision_threshold is not None
    assert experiment.predictions
    assert len(experiment.predictions) == len(head.files)

    for prediction in experiment.predictions:
        assert 0 <= prediction.probability <= 1
        assert prediction.explanation_method == ExplanationMethod.EXACT_LINEAR_LOG_ODDS
        assert len(prediction.feature_attributions) == 9
        assert prediction.limitations
        log_odds = log(prediction.probability / (1 - prediction.probability))
        reconstructed = prediction.baseline_log_odds + sum(
            item.contribution for item in prediction.feature_attributions
        )
        assert abs(reconstructed - log_odds) < 1e-3

    # Highest-churn file should receive a higher predicted probability than the coldest file.
    by_path = {item.path: item.probability for item in experiment.predictions}
    assert by_path["mod00.py"] > by_path["mod11.py"]


def test_experiment_is_deterministic() -> None:
    snapshots, head = make_signal_snapshots(n_commits=60)
    service = PredictiveMLService()
    first = service.run(snapshots, head, candidates=(ModelKind.LOGISTIC_REGRESSION,))
    second = service.run(snapshots, head, candidates=(ModelKind.LOGISTIC_REGRESSION,))
    assert first == second


def test_hist_gradient_boosting_ablation_explanations() -> None:
    snapshots, head = make_signal_snapshots(n_commits=75)
    experiment = PredictiveMLService().run(
        snapshots, head, candidates=(ModelKind.HIST_GRADIENT_BOOSTING,)
    )
    assert experiment.status == ExperimentStatus.EVALUATED
    assert experiment.predictions
    assert all(
        p.explanation_method == ExplanationMethod.FEATURE_ABLATION
        and len(p.feature_attributions) == 9
        and all("ablation" in (item.note or "") for item in p.feature_attributions)
        for p in experiment.predictions
    )


def test_insufficient_data_reports_honestly_without_predictions() -> None:
    snapshots, head = make_signal_snapshots(n_commits=9, n_files=4)
    experiment = PredictiveMLService().run(snapshots, head)
    assert experiment.status == ExperimentStatus.INSUFFICIENT_DATA
    assert experiment.insufficient_reason
    assert "history" in experiment.insufficient_reason.lower()
    assert experiment.predictions == ()
    assert experiment.held_out_metrics is None
    assert experiment.selected_model is None
    assert experiment.limitations


def test_baseline_selected_when_no_learnable_signal() -> None:
    # Constant features across all files: no model can beat the historical frequency baseline.
    start = datetime(2024, 1, 1, tzinfo=UTC)
    cumulative = {
        f"f{i}.py": FileSnapshotStats(
            change_count=1,
            insertions=5,
            deletions=5,
            churn=10,
            unique_contributors=1,
            is_alive=True,
        )
        for i in range(6)
    }
    snapshots = []
    changed_toggle = True
    for i in range(50):
        changed = ("f0.py", "f1.py") if changed_toggle else ("f2.py", "f3.py")
        changed_toggle = not changed_toggle
        snapshots.append(
            EvolutionSnapshot(
                commit_sha=f"c{i:03d}",
                commit_date=start + timedelta(days=i),
                files=dict(cumulative),
                changed_in_commit=changed,
            )
        )
    head = EvolutionSnapshot(
        commit_sha="c049",
        commit_date=start + timedelta(days=49),
        files=dict(cumulative),
        changed_in_commit=(),
    )
    experiment = PredictiveMLService().run(
        snapshots, head, candidates=(ModelKind.LOGISTIC_REGRESSION,)
    )
    assert experiment.status == ExperimentStatus.EVALUATED
    assert experiment.selected_model == ModelKind.HISTORICAL_FREQUENCY
    assert experiment.beats_baseline is False
    assert any("baseline" in w.lower() for w in experiment.warnings)
    assert experiment.predictions
    assert all(
        p.explanation_method == ExplanationMethod.CONSTANT_BASELINE and p.feature_attributions == ()
        for p in experiment.predictions
    )


def test_window_config_is_validated() -> None:
    try:
        WindowSpec(gap_commits=0)
    except ValueError:
        return
    raise AssertionError("gap_commits=0 must be rejected to prevent label leakage")


def test_end_to_end_ml_pipeline_on_real_git_repository(tmp_path: Path) -> None:
    repo = init_repo(tmp_path / "imports" / "ml-repo")
    rng = random.Random(11)
    files = [f"pkg/mod{i:02d}.py" for i in range(12)]
    for path in files:
        write_file(repo, path, "x = 1\n")
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-qm", "initial")

    for i in range(45):
        touched = [path for path in files if rng.random() < (0.65 - 0.04 * files.index(path))]
        for path in touched:
            write_file(repo, path, f"x = {i}\n" + "# padding\n" * (1 + i % 4))
        run_git(repo, "add", ".")
        run_git(repo, "commit", "-qm", f"change {i}")

    git_service = GitIntelligenceService(Settings(_env_file=None, clone_root=tmp_path / "imports"))
    with git_service.open_repository(RepositorySource(kind="local", value=str(repo))) as repository:
        history = git_service.extract_history(repository)
    engine = EvolutionEngine()
    snapshots = list(engine.iter_snapshots(history))
    head = engine.head_snapshot(history)
    assert head.files
    assert not head.changed_in_commit

    experiment = PredictiveMLService().run(
        snapshots,
        head,
        window=WindowSpec(
            min_history_commits=20,
            min_positive_samples=6,
            min_negative_samples=6,
            min_fold_test_rows=6,
            lookback_commits=5,
        ),
        candidates=(ModelKind.LOGISTIC_REGRESSION,),
    )
    assert experiment.status == ExperimentStatus.EVALUATED
    assert len(experiment.predictions) == len(head.files)
    assert experiment.dataset.rows > 0
    assert experiment.folds
    assert experiment.held_out_metrics is not None
