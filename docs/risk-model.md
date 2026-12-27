# Explainable Risk Engine (Module E)

## Problem it solves

A risk score without its formula, metrics, and evidence is not actionable: engineers cannot verify
why a module was flagged or what to investigate. CodeDNA's risk engine produces **deterministic,
fully explained indicators** from graph structure (M3) and historical evolution (M4). Deterministic
findings are deliberately separate from probabilistic ML outputs (M6) — they are auditable rules,
not defect predictions.

## How it works internally

```
GraphAnalysis (M3: file/package graphs, edge-scoped metrics, cycles)
EvolutionAnalysis (M4: churn, contributors, co-change, lifecycle)
CommitHistory (M1: optional, provides concrete commit-SHA evidence)
        │
        ▼
RiskEngine.assess() → RiskAssessment(formula_version="1.0.0", findings[], warnings[])
   ├── hotspot                  churn + cyclomatic complexity
   ├── change_amplification     fan-in (importers) + churn
   ├── complexity               max function McCabe complexity
   ├── contributor_concentration single-author ownership + churn
   ├── structural_cycle         imports SCC cycles + churn
   ├── package_cycle            depends_on SCC cycles
   └── temporal_coupling        co-change confidence + churn
```

Every `RiskFinding` carries: `id`, `category`, `severity`, `target`, `score`, `formula_version`,
`formula` (human-readable), `assumptions`, `metrics`, `evidence` (`EvidenceItem` records with
commit SHAs/dates or graph/co-change references), `explanation`, `suggested_investigation`,
`confidence`, `evidence_completeness`, and `limitations`.

## Formulas and thresholds

All scores are clipped to `[0, 1]`. `churn = insertions + deletions` (binary files excluded);
`churn_ref = max(min_churn_reference=50, 95th percentile of file churn)`;
`churn_norm = min(churn / churn_ref, 1)`;
`complexity_norm = min(max(0, cyclomatic - 10) / 20, 1)`;
`fan_in_norm = min(fan_in / 10, 1)`. All thresholds are configurable via `RiskThresholds`.

| Category | Score formula | Emission gate |
| --- | --- | --- |
| Hotspot | `0.6 * churn_norm + 0.4 * complexity_norm` | score ≥ 0.45 |
| Change amplification | `0.55 * fan_in_norm + 0.45 * churn_norm` | fan_in ≥ 3, churn_norm ≥ 0.3, score ≥ 0.45 |
| Complexity | `complexity_norm` | cyclomatic > 20 |
| Contributor concentration | `0.6 * (1 - 1/unique_contributors) + 0.4 * churn_norm` | 1 contributor, ≥ 3 changes |
| Structural cycle | `0.5 * min(mean_cycle_churn / churn_ref, 1) + 0.5 * min(size / 5, 1)` | imports SCC |
| Package cycle | `min(0.4 + 0.15 * size, 1)` | depends_on SCC |
| Temporal coupling | `0.5 * confidence + 0.5 * max(churn_norm_a, churn_norm_b)` | ≥ 3 co-changes, confidence ≥ 0.6 |

Severity bands: `CRITICAL ≥ 0.75`, `HIGH ≥ 0.60`, `MEDIUM ≥ 0.45`, else `LOW`.

**Evidence completeness and confidence** are computed explicitly:

```
history_coverage   = min(commits / 20, 1)
graph_coverage     = matched_files / max(1, graph_files, evolution_files)
evidence_strength  = min(len(evidence) / 3, 1)
completeness       = 0.4 * history_coverage + 0.3 * graph_coverage + 0.3 * evidence_strength
confidence         = min(1, 0.45 + 0.55 * completeness) * quality_cap
```

`quality_cap = 0.6` when history is shallow or truncated; that caveat is also appended to each
finding's `limitations`. Findings are deduplicated by `(category, target)` keeping the highest
score, sorted deterministically, and capped with an explicit warning.

## How to test it

```powershell
Push-Location backend
.\.venv\Scripts\python -m pytest -q tests/test_risk_engine.py tests/test_risk_integration.py
Pop-Location
```

Tests verify every required explanation field, exact formula metrics, concrete commit-SHA evidence,
cycle and coupling detection, quality caps, deterministic output, finding limits, and an end-to-end
real-Git-repository pipeline.

## What to understand before an interview

- **Why deterministic rules before ML?** Rules are reproducible, require no training data, and are
  immediately explainable to a maintainer. They also establish an interpretable baseline that ML
  must justify adding value over.
- **Why is `confidence` not a probability?** It is an evidence-completeness heuristic (history
  depth, graph coverage, number of evidence items), not a calibrated likelihood of defects. The
  field is named and documented accordingly, and every finding states this limitation.
- **Why combine churn with structure?** Churn alone flags volatile but harmless scratch files;
  fan-in alone flags stable foundational interfaces. Their combination highlights components that
  change often *and* many others depend on — genuine change-amplification hotspots.
- **Why include both structural and temporal coupling?** Static import cycles are compile-time
  risks; co-change coupling reveals hidden runtime or data contracts that imports do not express.
- **Trade-off:** percentile-based `churn_ref` adapts to repository size, but small repositories fall
  back to `min_churn_reference=50` so scores are not inflated by tiny samples.
