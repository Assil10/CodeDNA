# Research Limitations and Validity Boundaries (M10)

CodeDNA is an **engineering and research platform**, not a certified defect predictor or an
authoritative audit tool. This document consolidates the limits established while implementing
modules A–H so that findings and predictions are read with the right epistemic care.

## 1. Repository ingestion and Git history

- **First-parent history.** Churn, snapshots, and commit sequences follow the first-parent chain.
  Side-branch commits are represented by their merge commit, so branch-local intermediate states are
  not analyzed individually.
- **Truncation and shallow clones.** `CODENA_MAX_COMMITS_PER_ANALYSIS` and shallow clones bound
  the evidence window. Every analysis records `truncated` and warnings; risk confidence is capped
  at `0.6` when history is shallow or truncated.
- **Rename detection is heuristic.** Git similarity-based rename resolution and canonical path
  aliases reconnect most moves, but copy detection, large rewrites, and file splits remain
  approximate. Aliases are displayed alongside canonical paths so the uncertainty is visible.
- **`author_date` ordering.** Temporal ordering uses author date with a topology-aware Kahn sort
  keyed by `(author_date, sha)`; clock skew on a contributor's machine can still distort apparent
  chronology. Committer date is retained for inspection but does not drive feature windows.
- **Untrusted input.** Remote hosts are allow-listed, local paths are confined, and repository
  content is only parsed as text — never executed. Dynamic behavior, generated code, and CI-time
  dependencies are outside the analysis.

## 2. Static analysis and graph reconstruction

- **Parsed languages.** Python uses `ast` with explicit McCabe complexity (cross-checked against
  Radon); JavaScript/TypeScript/TSX use Tree-sitter. Other languages appear in Git history but
  contribute no import/call edges.
- **Confirmed vs inferred.** Static imports are marked `confirmed`; call/dependency inferences are
  marked `inferred` and separated in confidence fields. Neither proves runtime behavior.
- **Dynamic dispatch and reflection.** Runtime imports, dependency injection, decorators, and
  generated modules can create real couplings absent from the graph, and static imports can point
  to optional code paths that never execute.
- **Package projection.** Package-level `depends_on` edges are a weighted aggregation of file-level
  `imports` through an explicit, auditable `file_to_package` mapping. Relative or aliased imports
  may remain unresolved and are reported as warnings rather than silently guessed.

## 3. Deterministic risk indicators

- **Heuristics, not probabilities.** `RiskEngine` (`FORMULA_VERSION = "1.0.0"`) produces scores from
  explicit formulas over churn, coupling, complexity, ownership, and instability. A score is a
  ranking signal, **not** a probability of failure, defect density, or outage.
- **Evidence completeness.** Every finding carries metrics, historical evidence, assumptions,
  limitations, a suggested investigation, confidence, and evidence completeness. Confidence is an
  evidence-quality heuristic driven by history coverage, graph coverage, and evidence count.
- **Thresholds and percentiles.** Churn and coupling indicators use repository-relative percentiles;
  a small repository can produce unstable thresholds and fewer candidates.
- **Determinism is separate from ML.** Deterministic findings are stored and rendered independently
  of predictive model status. A model with `insufficient_data` never suppresses a risk finding.

## 4. Experimental predictive ML

- **Task scope.** The model estimates *which canonical file paths are likely to change* in a fixed
  future window `[t + gap, t + gap + horizon)`. It does **not** predict bugs, crashes, security
  incidents, or maintenance cost.
- **Prior-only features.** Nine cumulative evolution features are computed strictly from commits
  before `t`. Static HEAD complexity/coupling is deliberately excluded from backtesting to prevent
  temporal leakage, even though it is useful for deterministic risk.
- **Split discipline.** Purged expanding-window folds use `purge = gap + horizon`; model and
  threshold selection happen on validation folds only, and the final fold is held out. Random row
  splits are never used.
- **Baseline as a first-class result.** `HistoricalFrequency` is mandatory. A candidate is selected
  only when it beats baseline validation PR-AUC by at least `min_validation_lift` (default `0.01`).
  Otherwise the baseline is returned explicitly.
- **Honest insufficiency.** Fewer than `min_history_commits`, too few positive/negative labels, or
  fewer than two valid purged folds produces `insufficient_data` with zero predictions and a
  concrete reason. Single-class folds report `None` metrics instead of fabricated zeros.
- **Calibration and generalizability.** PR-AUC, ROC-AUC, precision/recall/F1, Brier, ECE, and
  calibration bins are reported on the held-out period, but a single repository's temporal holdout
  is not external validation across organizations, languages, or development cultures.
  Logistic-regression attributions are exact standardized log-odds contributions;
  `HistGradientBoosting` uses approximate single-feature ablation and does not assign interaction
  effects.
- **Non-causal.** Historical change frequency is correlated with future change frequency by
  construction; predictions must not be used for individual performance evaluation or to penalize
  contributors.

## 5. Platform and deployment boundaries

- **Sync vs Celery.** `sync` mode executes inline for deterministic local runs and E2E tests;
  `celery` mode queues runs for large repositories. Queue latency and worker restarts can leave
  runs in `queued`/`running` until a worker picks them up.
- **Artifact integrity.** Large graphs and reports live under `CODENA_ARTIFACT_ROOT` with SHA-256
  checksums in the database. Integrity is verified on read; the store does not provide replication
  or backup by itself.
- **Authentication.** When `CODENA_AUTH_ENABLED=true`, analysis endpoints require a bearer token;
  health endpoints stay public. The frontend keeps tokens in memory only. CodeDNA does not
  implement multi-tenant authorization or per-user repository ACLs.
- **Scalability.** Default limits (`500 MB`, `10,000` commits, `20,000` files per snapshot,
  `300 s` clone timeout) protect a single-process modular monolith. Very large monorepos may
  require tuned limits or external orchestration.

## 6. Recommended use

1. Start with **deterministic findings and their evidence**, not the ML score.
2. Treat ML output as a **review-prioritization experiment** and compare it against the reported
   historical-frequency baseline on the held-out period before trusting it.
3. Respect the `evidence_window`, `truncated`, `confidence`, and `limitations` fields on every run.
4. Use JSON/PDF reports with their checksums as the shareable record of an analysis.

## Interview takeaways

- **Honest failure modes are a feature.** Explicit `insufficient_data`, `None` metrics for
  single-class folds, and a mandatory baseline prevent a demo-grade model from being mistaken for
  a validated product.
- **Leakage is the central risk in temporal ML.** Snapshot-before-commit, topology-aware ordering,
  fixed label windows, purging, and validation-only selection each close a distinct leakage path.
- **Separate descriptive, deterministic, and predictive claims.** Each has a different validity
  domain; conflating them is how static-analysis tools lose credibility.
