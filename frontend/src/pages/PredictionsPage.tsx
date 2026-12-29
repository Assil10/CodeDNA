import { FlaskConical } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ExperimentRead, MetricSummary } from '../lib/api';
import { dateTime, decimal, integer, percent } from '../lib/format';
import { GroundedExplanationView } from '../components/GroundedExplanationView';
import { Badge, Card, EmptyState, Notice, PageHeader } from '../components/Ui';

const AXIS_STYLE = { stroke: '#94a3b8', fontSize: 11 };
const TOOLTIP_STYLE = {
  backgroundColor: '#111c30',
  border: '1px solid #24344f',
  borderRadius: 6,
  fontSize: 12,
  color: '#e2e8f0',
};

function MetricsRow({ label, value }: { label: string; value: MetricSummary | null }) {
  return (
    <div className="rounded border border-line bg-elevated/60 p-4">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">{label}</p>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
        {(
          [
            ['PR-AUC', value?.pr_auc, percent],
            ['ROC-AUC', value?.roc_auc, percent],
            ['Precision', value?.precision, percent],
            ['Recall', value?.recall, percent],
            ['F1', value?.f1, percent],
            ['Brier', value?.brier_score, decimal],
            ['ECE', value?.ece, decimal],
            ['Prevalence', value?.prevalence, percent],
          ] as const
        ).map(([name, number, formatter]) => (
          <div key={name} className="flex justify-between gap-2">
            <dt className="text-muted">{name}</dt>
            <dd className="font-mono text-slate-100">{formatter(number)}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 font-mono text-[10px] text-muted">
        n={integer(value?.sample_count)} · positives={integer(value?.positive_count)} · threshold=
        {decimal(value?.decision_threshold, 2)}
      </p>
    </div>
  );
}

function ExperimentDetails({ experiment }: { experiment: ExperimentRead }) {
  const data = experiment.experiment;
  const calibration = data.held_out_metrics?.calibration_bins ?? [];
  const bins = calibration.map((bin) => ({
    name: `[${bin.lower.toFixed(1)}, ${bin.upper.toFixed(1)})`,
    predicted: bin.mean_predicted,
    observed: bin.observed_rate,
    count: bin.count,
  }));

  return (
    <div className="space-y-6">
      <Notice tone="warning">
        <FlaskConical className="mr-1.5 inline h-3.5 w-3.5 align-text-bottom" aria-hidden="true" />
        Experimental research output — not a deterministic risk score. Features are computed
        strictly before each boundary, labels use a fixed future horizon, evaluation uses purged
        expanding-window time splits, and the historical-frequency baseline is the mandatory
        comparator.
      </Notice>

      <Card title="Grounded experiment summary" subtitle="Generated only from stored backtest metrics.">
        <GroundedExplanationView explanation={experiment.summary_explanation} />
      </Card>

      <div className="grid gap-4 md:grid-cols-3">
        <MetricsRow label="Validation (model selection)" value={data.validation_metrics} />
        <MetricsRow label="Held-out (model)" value={data.held_out_metrics} />
        <MetricsRow label="Held-out (baseline)" value={data.baseline_held_out_metrics} />
      </div>

      <Card
        title="Calibration on held-out period"
        subtitle="Mean predicted probability versus observed positive rate per bin."
      >
        {bins.length === 0 ? (
          <EmptyState
            title="No calibration bins"
            message="The held-out set has no populated probability bins."
          />
        ) : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bins} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
                <CartesianGrid stroke="#24344f" strokeDasharray="3 3" />
                <XAxis dataKey="name" tick={AXIS_STYLE} />
                <YAxis tick={AXIS_STYLE} domain={[0, 1]} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="predicted" fill="#38bdf8" name="Mean predicted" />
                <Bar dataKey="observed" fill="#fbbf24" name="Observed rate" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Candidate models" subtitle="Selected on validation folds only.">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line text-[11px] uppercase tracking-wider text-muted">
              <tr>
                <th className="py-2 pr-2">Model</th>
                <th className="py-2 pr-2 text-right">Val PR-AUC</th>
                <th className="py-2 text-right">Held-out PR-AUC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {data.candidate_results.map((candidate) => (
                <tr key={candidate.model}>
                  <td className="py-2 pr-2 font-mono text-slate-200">
                    {candidate.model}
                    {candidate.model === data.selected_model && (
                      <span className="ml-2 text-[10px] text-accent">selected</span>
                    )}
                  </td>
                  <td className="py-2 pr-2 text-right font-mono">
                    {percent(candidate.validation_pr_auc)}
                  </td>
                  <td className="py-2 text-right font-mono">
                    {percent(candidate.held_out_pr_auc)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted">
            Beats baseline on held-out: <span className="font-mono">{String(data.beats_baseline)}</span>
          </p>
        </Card>

        <Card title="Window and dataset" subtitle="Fixed lookback, gap, and horizon semantics.">
          <dl className="grid grid-cols-2 gap-2 font-mono text-[11px]">
            <div><dt className="text-muted">Lookback</dt><dd>{data.window.lookback_commits} commits</dd></div>
            <div><dt className="text-muted">Gap</dt><dd>{data.window.gap_commits} commits</dd></div>
            <div><dt className="text-muted">Horizon</dt><dd>{data.window.horizon_commits} commits</dd></div>
            <div><dt className="text-muted">Folds</dt><dd>{data.folds.length}</dd></div>
            <div><dt className="text-muted">Rows</dt><dd>{integer(data.dataset.rows)}</dd></div>
            <div><dt className="text-muted">Positive rate</dt><dd>{percent(data.dataset.rows ? data.dataset.positive_rows / data.dataset.rows : null)}</dd></div>
            <div><dt className="text-muted">Boundaries</dt><dd>{integer(data.dataset.active_commit_boundaries)}</dd></div>
            <div><dt className="text-muted">Tracked paths</dt><dd>{integer(data.dataset.tracked_paths)}</dd></div>
          </dl>
          <p className="mt-3 text-[11px] text-muted">
            ML version {data.ml_version} · dataset{' '}
            {dateTime(data.dataset.first_commit_date)} → {dateTime(data.dataset.last_commit_date)}
          </p>
        </Card>
      </div>

      {data.folds.length > 0 && (
        <Card title="Time-based folds" subtitle="Purged expanding-window splits; no random row splits.">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-[11px] uppercase tracking-wider text-muted">
                <tr>
                  <th className="py-2 pr-2">Fold</th>
                  <th className="py-2 pr-2 text-right">Purge</th>
                  <th className="py-2 pr-2 text-right">Train / Test</th>
                  <th className="py-2 pr-2 text-right">Model PR-AUC</th>
                  <th className="py-2 text-right">Baseline PR-AUC</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {data.folds.map((fold) => (
                  <tr key={fold.fold_index}>
                    <td className="py-2 pr-2 font-mono">{fold.fold_index}</td>
                    <td className="py-2 pr-2 text-right font-mono">{fold.purge_commits}</td>
                    <td className="py-2 pr-2 text-right font-mono">
                      {integer(fold.train_rows)} / {integer(fold.test_rows)}
                    </td>
                    <td className="py-2 pr-2 text-right font-mono">
                      {percent(fold.metrics.pr_auc)}
                    </td>
                    <td className="py-2 text-right font-mono">
                      {percent(fold.baseline_metrics.pr_auc)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Card
        title="Current-state predictions"
        subtitle="Per-file probabilities with exact log-odds or ablation feature attributions."
      >
        {data.predictions.length === 0 ? (
          <EmptyState
            title="No predictions"
            message="No validated model exceeded the baseline; no probabilities are emitted."
          />
        ) : (
          <div className="space-y-4">
            {data.predictions.map((prediction) => (
              <div key={prediction.path} className="rounded-md border border-line bg-elevated/40 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs text-accent">{prediction.path}</span>
                  <span className="font-mono text-sm text-slate-100">
                    {percent(prediction.probability)}
                  </span>
                </div>
                <p className="mt-1 font-mono text-[10px] text-muted">
                  {prediction.model} · {prediction.explanation_method} · baseline log-odds{' '}
                  {decimal(prediction.baseline_log_odds)}
                </p>
                {prediction.feature_attributions.length > 0 && (
                  <table className="mt-2 w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-line text-muted">
                      <tr>
                        <th className="py-1 pr-2">Feature</th>
                        <th className="py-1 pr-2 text-right">Value</th>
                        <th className="py-1 text-right">Log-odds contribution</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line/50">
                      {prediction.feature_attributions.map((attribution) => (
                        <tr key={attribution.feature}>
                          <td className="py-1 pr-2 text-slate-200">{attribution.feature}</td>
                          <td className="py-1 pr-2 text-right">{decimal(attribution.value)}</td>
                          <td className="py-1 text-right text-slate-100">
                            {attribution.contribution >= 0 ? '+' : ''}
                            {decimal(attribution.contribution)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {experiment.prediction_explanations[prediction.path] && (
                  <div className="mt-3">
                    <GroundedExplanationView
                      explanation={experiment.prediction_explanations[prediction.path]}
                    />
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>

      {data.warnings.length > 0 && (
        <Notice tone="warning">Warnings: {data.warnings.join(' · ')}</Notice>
      )}
    </div>
  );
}

export function PredictionsPage({ experiment }: { experiment?: ExperimentRead | null }) {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Predictive research"
        description="Temporally validated instability experiments with explicit baselines, calibration, and feature attributions."
      />

      {!experiment ? (
        <EmptyState
          title="No experiment recorded"
          message="Select a succeeded analysis run to inspect its ML methodology and results."
        />
      ) : experiment.experiment.status === 'insufficient_data' ? (
        <Card title="Insufficient data — no validated model available">
          <Badge value="insufficient_data" />
          <p className="mt-3 text-sm text-slate-200">
            {experiment.experiment.insufficient_reason ??
              'This repository does not meet the minimum history and class balance requirements.'}
          </p>
          <p className="mt-2 text-xs text-muted">
            No predictions are fabricated. Descriptive history, graphs, and deterministic risk
            findings remain fully available. Required minimums:{' '}
            {experiment.experiment.window.min_history_commits} commits,{' '}
            {experiment.experiment.window.min_positive_samples} positive and{' '}
            {experiment.experiment.window.min_negative_samples} negative samples, with at least{' '}
            {experiment.experiment.window.n_folds} purged validation folds.
          </p>
          <div className="mt-4">
            <GroundedExplanationView explanation={experiment.summary_explanation} />
          </div>
          <p className="mt-3 font-mono text-[11px] text-muted">
            Dataset rows: {integer(experiment.experiment.dataset.rows)} · positive:{' '}
            {integer(experiment.experiment.dataset.positive_rows)} · negative:{' '}
            {integer(experiment.experiment.dataset.negative_rows)} · tracked paths:{' '}
            {integer(experiment.experiment.dataset.tracked_paths)}
          </p>
        </Card>
      ) : (
        <ExperimentDetails experiment={experiment} />
      )}
    </div>
  );
}
