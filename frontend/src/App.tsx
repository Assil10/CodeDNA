import { useEffect, useState } from 'react';
import { Activity, GitBranch, ShieldCheck } from 'lucide-react';
import { fetchConfigSummary, fetchHealth, type ConfigSummary, type HealthStatus } from './lib/api';

type BackendState =
  | { kind: 'loading' }
  | { kind: 'ready'; health: HealthStatus; config: ConfigSummary | null }
  | { kind: 'error'; message: string };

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

function StatusCard({ state }: { state: BackendState }) {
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

export default function App() {
  const [state, setState] = useState<BackendState>({ kind: 'loading' });

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    Promise.all([fetchHealth(controller.signal), fetchConfigSummary(controller.signal)])
      .then(([health, config]) => {
        if (active) setState({ kind: 'ready', health, config });
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          const message = error instanceof Error ? error.message : 'Unknown error';
          setState({ kind: 'error', message });
        }
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  return (
    <div className="min-h-screen bg-canvas text-slate-100">
      <header className="border-b border-line bg-surface/60">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <GitBranch className="h-6 w-6 text-accent" aria-hidden="true" />
            <div>
              <h1 className="text-lg font-semibold tracking-tight">CodeDNA</h1>
              <p className="text-xs text-muted">Repository Intelligence Platform</p>
            </div>
          </div>
          <span className="rounded border border-line bg-elevated px-2.5 py-1 font-mono text-xs text-accent">
            M0 · Foundation
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-8 px-6 py-10">
        <section className="space-y-3">
          <h2 className="text-2xl font-semibold tracking-tight">
            Architectural evolution, measured from repository history
          </h2>
          <p className="max-w-3xl text-sm leading-relaxed text-muted">
            CodeDNA combines Git history, static structure, architectural graphs, explainable risk
            indicators, and temporally validated experiments into one evidence-backed model of how a
            codebase changes over time.
          </p>
        </section>

        <StatusCard state={state} />

        <section className="grid gap-5 md:grid-cols-2">
          <div className="rounded-lg border border-line bg-surface p-5">
            <div className="flex items-center gap-2 text-accent">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              <h3 className="text-sm font-semibold">Engineering foundation</h3>
            </div>
            <ul className="mt-3 space-y-2 text-sm text-muted">
              <li>FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL</li>
              <li>React · TypeScript · Vite · Tailwind CSS</li>
              <li>Structured JSON logging and typed configuration</li>
              <li>Pytest, Vitest, Ruff, Mypy, ESLint, GitHub Actions</li>
            </ul>
          </div>
          <div className="rounded-lg border border-line bg-surface p-5">
            <h3 className="text-sm font-semibold text-accent">Milestone roadmap</h3>
            <div className="mt-3 flex flex-wrap gap-2">
              {MILESTONES.map((milestone, index) => (
                <span
                  key={milestone}
                  className={`rounded px-2 py-1 font-mono text-xs ${
                    index === 0
                      ? 'border border-accent/40 bg-accent/10 text-accent'
                      : 'border border-line bg-elevated text-muted'
                  }`}
                >
                  {milestone}
                </span>
              ))}
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
