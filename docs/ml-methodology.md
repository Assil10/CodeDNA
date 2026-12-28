# Predictive ML Methodology (Module F)

## Problem it solves

Predicting which files are likely to change soon is useful for review focus and refactoring
priorities — but it is easy to build a deceptively accurate-looking model by leaking future
information into features or evaluating on random rows. CodeDNA treats prediction as an
**experimental research module** with fixed windows, purged time-based splits, mandatory simple
baselines, calibration reporting, per-prediction attributions, and honest insufficiency reporting.

## Task definition

- **Unit:** one canonical file path at one commit boundary *t* (renames resolved by M4).
- **Features:** cumulative statistics computed strictly from commits with timestamp `< t`
  (M4 `EvolutionSnapshot.files`). Nine prior-only features:
  `log_change_count`, `log_churn`, `churn_per_change`, `insertions_per_change`,
  `deletions_per_change`, `unique_contributors`, `recent_change_rate`, `recent_churn`,
  `days_since_first_seen`.
- **Label:** `1` if the path appears in `changed_in_commit` of any commit in the fixed future
  window `[t + gap, t + gap + horizon)`; `0` otherwise. `gap >= 1` guarantees the target commit
  itself is never part of the label window. Trailing boundaries with an incomplete window are
  excluded rather than producing short-horizon labels.
- **Candidates:** `LogisticRegression` (standardized, interpretable) and
  `HistGradientBoostingClassifier` (non-linear). `HistoricalFrequency` is a constant-probability
  baseline fitted on training prevalence, not an optional extra.

```
EvolutionEngine.iter_snapshots() ──► FeatureExtractor.update(boundary) ──► feature vectors
                                  └─► labels from snapshots[i+gap : i+gap+horizon]
                                                        │
                            purged expanding-window folds (purge = gap + horizon)
                                                        │
            validation folds → threshold + model selection (must beat baseline by >= lift)
            held-out fold    → PR-AUC, ROC-AUC, P/R/F1, Brier, ECE, calibration bins
                                                        │
                   fit selected model on all eligible pre-purge rows → HEAD predictions
```

## Leakage controls

1. **Snapshot-before-commit (M4).** `EvolutionSnapshot.files` is yielded before applying its own
   commit, so no feature sees current or future changes. `head_snapshot()` applies the full history
   for inference at HEAD only.
2. **Topology-aware chronology (M4).** Commits are ordered with a Kahn topological sort keyed by
   `(author_date, sha)` so equal one-second Git timestamps cannot place a child before its parent.
3. **Purge gap.** A fold at split `s` trains only on rows with `commit_index < s - purge`, where
   `purge = gap + horizon`. Consequently every training label window ends strictly before `s`,
   and rows in `[s - purge, s)` are dropped instead of being assigned to either side.
4. **Threshold and model selection on validation folds only.** The F1-optimal decision threshold
   and candidate choice come from all folds except the final held-out fold. A candidate must beat
   the baseline's validation PR-AUC by at least `min_validation_lift` (default 0.01) to be
   selected; otherwise the baseline is returned explicitly.
5. **No static HEAD features in backtesting.** Current complexity/fan-in from M3 describes the
   repository at HEAD; injecting it into historical rows would leak future structure. Only M4
   prior-evolution features train and evaluate the model.

## Metrics and calibration

- **PR-AUC** (`average_precision_score`): primary ranking metric on imbalanced change labels.
- **ROC-AUC**, **precision**, **recall**, **F1** at a validation-selected threshold.
- **Brier score** and **ECE** (10 equal-width bins) plus full `calibration_bins` counts,
  mean predicted probabilities, and observed rates.
- All threshold-dependent and probabilistic metrics are `None` with an explicit note when a fold
  contains only one class — never silently zero-filled or fabricated.

## Explanations

- Logistic regression: **exact** standardized linear log-odds contributions per feature,
  `sum(contributions) + intercept == logit(p)`. Verified in tests to `1e-3`.
- Histogram gradient boosting: **local single-feature ablation** against training medians
  (`logit(p_full) - logit(p_ablated)`), explicitly documented as approximate and non-additive
  because feature interactions are not assigned.
- Baseline: constant probability with no feature attributions and `constant_baseline` method.
- Every prediction includes experiment limitations stating it is an experimental change estimate,
  not a defect or failure probability.

## Honest insufficient-data behavior

An experiment returns `status = insufficient_data` with a concrete `insufficient_reason` and zero
predictions when history is shorter than `min_history_commits`, positive/negative samples fall
below `min_positive_samples` / `min_negative_samples`, or fewer than two valid purged expanding
folds exist (one for selection, one held-out). Candidate models that beat the baseline on
validation but fail on the held-out fold produce an explicit warning rather than a confident claim.

## How to test it

```powershell
Push-Location backend
.\\.venv\\Scripts\\python -m pytest -q tests/test_ml_dataset.py tests/test_ml_evaluation.py tests/test_ml_service.py
Pop-Location
```

Tests cover fixed label windows, feature invariance to future edits, purged fold boundaries,
metric/calibration formulas, single-class behavior, exact linear attributions, ablation
attributions, baseline selection, deterministic reruns, insufficient-data honesty, and an
end-to-end real-Git-repository pipeline.

## What to understand before an interview

- **What is temporal leakage?** Using any information from time `>= t` to predict an event after
  `t`. The classic mistake is random row splits on time-series data, where future churn appears in
  both train and test; purged time-based splits eliminate this.
- **Why PR-AUC instead of accuracy?** In real repositories most file-commit pairs do not change,
  so a model predicting "no change" everywhere can score high accuracy while being useless.
  PR-AUC focuses on the positive (changing) class.
- **Why a historical-frequency baseline?** It exposes whether complex features add real ranking
  power over "rank by how often files changed historically". If not, the honest answer is the
  baseline.
- **Why calibration matters?** A model can rank files well yet output badly miscalibrated
  probabilities. Brier score, ECE, and calibration bins show whether "0.7" really means 70%.
- **Why exact attributions for logistic regression?** Standardized feature value times learned
  coefficient gives an additive log-odds decomposition with no approximation, whereas tree
  attributions require an explicitly approximate method (here, ablation).
- **Trade-off:** fixed windows and purging discard recent history near HEAD from training; that is
  the price of a fixed-horizon, leakage-free evaluation.
