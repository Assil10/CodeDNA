import { useMemo, useState } from 'react';
import { AlertTriangle, Scale } from 'lucide-react';
import type { Finding, RunDetail } from '../lib/api';
import { dateTime, decimal, percent } from '../lib/format';
import { GroundedExplanationView } from '../components/GroundedExplanationView';
import {
  Badge,
  Card,
  EmptyState,
  Notice,
  PageHeader,
} from '../components/Ui';

function FindingCard({ finding }: { finding: Finding }) {
  const metrics = Object.entries(finding.metrics);
  return (
    <article className="space-y-3 rounded-lg border border-line bg-surface p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge value={finding.severity} />
            <span className="rounded border border-line bg-elevated px-2 py-0.5 font-mono text-[11px] text-slate-200">
              {finding.category.replaceAll('_', ' ')}
            </span>
            <span className="font-mono text-xs text-accent">{finding.target}</span>
          </div>
          <p className="mt-2 text-sm text-slate-200">{finding.explanation}</p>
        </div>
        <div className="text-right font-mono text-xs">
          <p className="text-lg text-slate-100">{percent(finding.score)}</p>
          <p className="text-[11px] text-muted">score · confidence {percent(finding.confidence)}</p>
          <p className="text-[11px] text-muted">
            evidence {percent(finding.evidence_completeness)} · v{finding.formula_version}
          </p>
        </div>
      </div>

      <div className="rounded border border-line bg-elevated/60 px-3 py-2 font-mono text-[11px] text-sky-200">
        {finding.formula}
      </div>

      {metrics.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {metrics.map(([key, value]) => (
            <span
              key={key}
              className="rounded border border-line bg-canvas px-2 py-1 font-mono text-[11px]"
            >
              <span className="text-muted">{key}=</span>
              <span className="text-slate-100">{String(value)}</span>
            </span>
          ))}
        </div>
      )}

      {finding.evidence.length > 0 && (
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
            Historical evidence ({finding.evidence.length})
          </p>
          <ul className="mt-1.5 space-y-1">
            {finding.evidence.map((item, index) => (
              <li
                key={`${item.kind}-${item.reference}-${index}`}
                className="rounded border border-line/70 bg-canvas/40 px-2.5 py-1.5 text-[11px]"
              >
                <span className="font-mono text-accent">
                  {item.kind}: {item.reference}
                </span>
                {item.date && <span className="ml-2 text-muted">{dateTime(item.date)}</span>}
                <p className="text-slate-300">{item.detail}</p>
              </li>
            ))}
          </ul>
        </div>
      )}

      <GroundedExplanationView explanation={finding.grounded_explanation} />

      <p className="text-xs text-slate-300">
        <span className="font-semibold text-slate-100">Suggested investigation: </span>
        {finding.suggested_investigation}
      </p>

      {finding.limitations.length > 0 && (
        <div className="text-[11px] text-amber-200/80">
          <span className="font-semibold">Limitations: </span>
          {finding.limitations.join(' · ')}
        </div>
      )}
    </article>
  );
}

export function RiskPage({ detail }: { detail?: RunDetail }) {
  const [severity, setSeverity] = useState('all');
  const [category, setCategory] = useState('all');

  const findings = useMemo(() => detail?.findings ?? [], [detail]);
  const categories = useMemo(
    () => [...new Set(findings.map((finding) => finding.category))].sort(),
    [findings],
  );
  const filtered = useMemo(
    () =>
      findings.filter(
        (finding) =>
          (severity === 'all' || finding.severity === severity) &&
          (category === 'all' || finding.category === category),
      ),
    [findings, severity, category],
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Explainable risk"
        description="Deterministic, evidence-backed indicators computed from explicit formulas. Stored separately from experimental ML predictions."
      />

      <Notice>
        <Scale className="mr-1.5 inline h-3.5 w-3.5 align-text-bottom" aria-hidden="true" />
        These are heuristics, not certainties. Every finding includes its formula version, metrics,
        historical evidence, assumptions, evidence completeness, and an investigation suggestion.
        With shallow or truncated history, scores are capped to reflect incomplete evidence.
      </Notice>

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-line bg-surface px-4 py-3">
        <AlertTriangle className="h-4 w-4 text-amber-300" aria-hidden="true" />
        <span className="text-xs text-muted">
          {findings.length} findings · showing {filtered.length}
        </span>
        <label className="ml-auto flex items-center gap-2 text-xs text-muted">
          Severity
          <select
            value={severity}
            onChange={(event) => setSeverity(event.target.value)}
            aria-label="Filter findings by severity"
            className="rounded border border-line bg-canvas px-2 py-1 text-xs text-slate-200"
          >
            <option value="all">all</option>
            {['critical', 'high', 'medium', 'low'].map((value) => (
              <option key={value} value={value}>{value}</option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-xs text-muted">
          Category
          <select
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            aria-label="Filter findings by category"
            className="rounded border border-line bg-canvas px-2 py-1 text-xs text-slate-200"
          >
            <option value="all">all</option>
            {categories.map((value) => (
              <option key={value} value={value}>
                {value.replaceAll('_', ' ')}
              </option>
            ))}
          </select>
        </label>
      </div>

      {!detail ? (
        <EmptyState title="No run selected" message="Select a succeeded analysis run first." />
      ) : filtered.length === 0 ? (
        <Card>
          <EmptyState
            title="No findings match the filters"
            message="No deterministic risk indicator was raised for this selection."
          />
        </Card>
      ) : (
        <div className="space-y-4">
          {filtered.map((finding) => (
            <FindingCard key={finding.id} finding={finding} />
          ))}
        </div>
      )}

      <p className="text-right font-mono text-[11px] text-muted">
        Mean evidence completeness:{' '}
        {filtered.length
          ? percent(
              filtered.reduce((sum, item) => sum + item.evidence_completeness, 0) / filtered.length,
            )
          : decimal(null)}
      </p>
    </div>
  );
}
