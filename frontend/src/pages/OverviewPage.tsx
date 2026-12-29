import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Activity, GitBranch, Play, ShieldCheck } from 'lucide-react';
import {
  startAnalysis,
  type ConfigSummary,
  type Repository,
  type RunSummary,
} from '../lib/api';
import type { BackendState } from '../lib/backendState';
import { dateTime, integer, shortSha } from '../lib/format';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  MetricTile,
  Notice,
  PageHeader,
  WarningList,
} from '../components/Ui';

const MILESTONES = [
  'M1 Git Intelligence',
  'M2 Static Analysis',
  'M3 Architecture Graph',
  'M4 Evolution Engine',
  'M5 Risk Engine',
  'M6 Predictive ML',
  'M7 Backend Completion',
  'M8 Frontend Implementation',
  'M9 System Integration',
  'M10 Final Release',
];

export function StatusCard({ state }: { state: BackendState }) {
  if (state.kind === 'loading') {
    return (
      <div className="rounded-lg border border-line bg-surface p-5" role="status">
        <p className="text-sm text-muted">Checking backend connectivity…</p>
      </div>
    );
  }

  if (state.kind === 'error') {
    return (
      <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-5" role="alert">
        <p className="text-sm font-semibold text-amber-300">Backend unreachable</p>
        <p className="mt-1 text-xs text-amber-200/80">{state.message}</p>
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-line bg-surface p-5">
      <div className="flex items-center gap-2 text-emerald-400">
        <Activity className="h-4 w-4" aria-hidden="true" />
        <span className="text-sm font-semibold">Backend connected</span>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs uppercase tracking-wider text-muted">Service</dt>
          <dd className="mt-1 font-mono text-slate-100">{state.health.service}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wider text-muted">Version</dt>
          <dd className="mt-1 font-mono text-slate-100">{state.health.version}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wider text-muted">Environment</dt>
          <dd className="mt-1 font-mono text-slate-100">{state.health.environment}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wider text-muted">Languages</dt>
          <dd className="mt-1 font-mono text-slate-100">
            {state.config?.supported_languages.join(', ') ?? '—'}
          </dd>
        </div>
      </dl>
    </div>
  );
}

function AnalysisForm({
  config,
  onStarted,
}: {
  config: ConfigSummary | null;
  onStarted: (run: RunSummary) => void;
}) {
  const [kind, setKind] = useState<'remote' | 'local'>('remote');
  const [value, setValue] = useState('');
  const [branch, setBranch] = useState('');
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: () =>
      startAnalysis({
        source: { kind, value: value.trim() },
        branch: branch.trim() || undefined,
      }),
    onSuccess: (run) => {
      setValue('');
      setBranch('');
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
      void queryClient.invalidateQueries({ queryKey: ['repositories'] });
      onStarted(run);
    },
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (value.trim()) mutation.mutate();
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="flex gap-2">
        {(['remote', 'local'] as const).map((option) => (
          <button
            key={option}
            type="button"
            onClick={() => setKind(option)}
            aria-pressed={kind === option}
            className={`rounded border px-3 py-1 font-mono text-xs ${
              kind === option
                ? 'border-accent/50 bg-accent/10 text-accent'
                : 'border-line bg-elevated text-muted'
            }`}
          >
            {option}
          </button>
        ))}
      </div>
      <label className="block">
        <span className="text-xs text-muted">
          {kind === 'remote'
            ? 'Git URL (https:// or git@…)'
            : 'Path inside the configured clone root'}
        </span>
        <input
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder={
            kind === 'remote' ? 'https://github.com/owner/repo.git' : 'repo-name'
          }
          required
          className="mt-1 w-full rounded border border-line bg-canvas px-3 py-2 font-mono text-xs text-slate-100 outline-none focus:border-accent"
        />
      </label>
      <label className="block">
        <span className="text-xs text-muted">Branch (optional)</span>
        <input
          value={branch}
          onChange={(event) => setBranch(event.target.value)}
          placeholder="main"
          className="mt-1 w-full rounded border border-line bg-canvas px-3 py-2 font-mono text-xs text-slate-100 outline-none focus:border-accent"
        />
      </label>
      {config && config.allowed_clone_hosts.length > 0 && (
        <p className="text-[11px] text-muted">
          Allowed remote hosts: <span className="font-mono">{config.allowed_clone_hosts.join(', ')}</span>
        </p>
      )}
      <button
        type="submit"
        disabled={mutation.isPending || !value.trim()}
        className="flex items-center gap-2 rounded bg-accent px-4 py-2 text-xs font-semibold text-canvas transition hover:bg-sky-300 disabled:opacity-50"
      >
        <Play className="h-3.5 w-3.5" aria-hidden="true" />
        {mutation.isPending ? 'Starting…' : 'Start analysis'}
      </button>
      {mutation.isError && <ErrorState message={mutation.error.message} />}
    </form>
  );
}

export interface OverviewProps {
  backend: BackendState;
  runs: RunSummary[];
  repositories: Repository[];
  activeRunId: string | null;
  summary: Record<string, unknown> | undefined;
  warnings: string[];
  error: string | null;
  onSelectRun: (runId: string) => void;
  onAnalysisStarted: (run: RunSummary) => void;
  onRerun: (repositoryId: string) => void;
}

export function OverviewPage({
  backend,
  runs,
  repositories,
  activeRunId,
  summary,
  warnings,
  error,
  onSelectRun,
  onAnalysisStarted,
  onRerun,
}: OverviewProps) {
  const config = backend.kind === 'ready' ? backend.config : null;
  const activeRun = runs.find((run) => run.id === activeRunId) ?? null;
  const evidenceWindow = summary?.evidence_window as (string | null)[] | undefined;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview"
        description="Register a repository, monitor analysis runs, and jump into measured historical and architectural evidence."
        action={
          <span className="rounded border border-accent/40 bg-accent/10 px-2.5 py-1 font-mono text-xs text-accent">
            M8 · Frontend
          </span>
        }
      />

      <StatusCard state={backend} />

      {error && <ErrorState message={error} />}

      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Start an analysis" subtitle="Sources are validated server-side; code is never executed.">
          <AnalysisForm config={config} onStarted={onAnalysisStarted} />
        </Card>

        <Card
          title="Active run"
          subtitle={activeRun ? `Repository ${shortSha(activeRun.commit_sha)}` : 'No run selected'}
          className="lg:col-span-2"
        >
          {!activeRun ? (
            <EmptyState
              title="No analysis selected"
              message="Start an analysis above or choose a previous run from the list below."
            />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-3">
                <Badge value={activeRun.status} />
                <span className="font-mono text-xs text-muted">
                  commit {shortSha(activeRun.commit_sha)}
                </span>
                <span className="text-xs text-muted">started {dateTime(activeRun.started_at)}</span>
                {activeRun.repository_id && (
                  <button
                    type="button"
                    onClick={() => onRerun(activeRun.repository_id)}
                    className="ml-auto rounded border border-line bg-elevated px-2.5 py-1 text-xs text-slate-200 hover:border-accent/50"
                  >
                    Re-run pinned commit
                  </button>
                )}
              </div>
              {activeRun.error_message && <Notice tone="warning">{activeRun.error_message}</Notice>}
              <WarningList warnings={warnings.length > 0 ? warnings : activeRun.warnings} />
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <MetricTile label="Commits" value={integer(summary?.commits as number)} />
                <MetricTile label="Tracked files" value={integer(summary?.tracked_files as number)} />
                <MetricTile label="Co-change pairs" value={integer(summary?.co_change_pairs as number)} />
                <MetricTile label="Risk findings" value={integer(summary?.findings as number)} />
                <MetricTile label="Graph nodes" value={integer(summary?.graph_nodes as number)} />
                <MetricTile label="Graph edges" value={integer(summary?.graph_edges as number)} />
                <MetricTile
                  label="ML status"
                  value={String(summary?.ml_status ?? '—').replaceAll('_', ' ')}
                />
                <MetricTile label="Predictions" value={integer(summary?.predictions as number)} />
              </div>
              {evidenceWindow && (
                <p className="font-mono text-[11px] text-muted">
                  Evidence window: {evidenceWindow[0] ?? '—'} → {evidenceWindow[1] ?? '—'}
                </p>
              )}
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Recent runs" subtitle="Select a run to inspect across all pages.">
          {runs.length === 0 ? (
            <EmptyState title="No runs yet" message="Submitted analyses appear here." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-line text-[11px] uppercase tracking-wider text-muted">
                  <tr>
                    <th className="py-2 pr-3">Run</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Commit</th>
                    <th className="py-2">Started</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {runs.map((run) => (
                    <tr
                      key={run.id}
                      className={run.id === activeRunId ? 'bg-accent/5' : 'hover:bg-elevated/50'}
                    >
                      <td className="py-2 pr-3 font-mono">
                        <button
                          type="button"
                          onClick={() => onSelectRun(run.id)}
                          className="text-accent hover:underline"
                        >
                          {run.id.slice(0, 8)}
                        </button>
                      </td>
                      <td className="py-2 pr-3"><Badge value={run.status} /></td>
                      <td className="py-2 pr-3 font-mono text-muted">{shortSha(run.commit_sha)}</td>
                      <td className="py-2 text-muted">{dateTime(run.started_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Registered repositories" subtitle="Server paths are never exposed by the API.">
          {repositories.length === 0 ? (
            <EmptyState title="No repositories yet" message="Register one with the form on the left." />
          ) : (
            <div className="space-y-2">
              {repositories.map((repo) => (
                <div
                  key={repo.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-line bg-elevated/50 px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <GitBranch className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                    <span className="font-medium text-slate-100">{repo.name}</span>
                    <span className="font-mono text-[10px] text-muted">{repo.source_kind}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge value={repo.latest_run_status} />
                    {repo.latest_run_id && (
                      <button
                        type="button"
                        onClick={() => onSelectRun(repo.latest_run_id as string)}
                        className="font-mono text-accent hover:underline"
                      >
                        inspect
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        <Card title="Engineering foundation">
          <div className="flex items-center gap-2 text-accent">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            <span className="text-xs font-semibold">Untrusted input is isolated</span>
          </div>
          <ul className="mt-3 space-y-2 text-sm text-muted">
            <li>FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL</li>
            <li>React · TypeScript · Vite · Tailwind CSS</li>
            <li>Structured JSON logging and typed configuration</li>
            <li>Pytest, Vitest, Ruff, Mypy, ESLint, GitHub Actions</li>
          </ul>
        </Card>
        <Card title="Milestone roadmap">
          <div className="mt-1 flex flex-wrap gap-2">
            {MILESTONES.map((milestone, index) => (
              <span
                key={milestone}
                className={`rounded px-2 py-1 font-mono text-xs ${
                  index <= 7
                    ? 'border border-accent/40 bg-accent/10 text-accent'
                    : 'border border-line bg-elevated text-muted'
                }`}
              >
                {milestone}
              </span>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
