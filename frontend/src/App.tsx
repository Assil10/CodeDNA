import { useEffect, useState, type FormEvent } from 'react';
import { QueryClient, QueryClientProvider, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  BarChart3,
  FileBarChart2,
  FolderGit2,
  GitBranch,
  KeyRound,
  Network,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import {
  fetchConfigSummary,
  fetchHealth,
  rerunAnalysis,
  setAuthToken,
  type RunSummary,
} from './lib/api';
import type { BackendState } from './lib/backendState';
import { useRepositories, useRunDetail, useRuns } from './hooks/useRunData';
import { OverviewPage } from './pages/OverviewPage';
import { ExplorerPage } from './pages/ExplorerPage';
import { GraphPage } from './pages/GraphPage';
import { TimelinePage } from './pages/TimelinePage';
import { RiskPage } from './pages/RiskPage';
import { PredictionsPage } from './pages/PredictionsPage';
import { ReportsPage } from './pages/ReportsPage';

type PageId =
  | 'overview'
  | 'explorer'
  | 'graph'
  | 'timeline'
  | 'risk'
  | 'predictions'
  | 'reports';

const NAV_ITEMS: { id: PageId; label: string; icon: typeof GitBranch }[] = [
  { id: 'overview', label: 'Overview', icon: Activity },
  { id: 'explorer', label: 'Explorer', icon: FolderGit2 },
  { id: 'graph', label: 'Graph', icon: Network },
  { id: 'timeline', label: 'Timeline', icon: BarChart3 },
  { id: 'risk', label: 'Risk', icon: ShieldAlert },
  { id: 'predictions', label: 'Predictions', icon: Sparkles },
  { id: 'reports', label: 'Reports', icon: FileBarChart2 },
];

function currentPage(): PageId {
  const hash = window.location.hash.replace(/^#\/?/, '').toLowerCase();
  return NAV_ITEMS.some((item) => item.id === hash) ? (hash as PageId) : 'overview';
}

function AuthControl({ required }: { required: boolean }) {
  const [token, setToken] = useState('');
  const [active, setActive] = useState(false);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAuthToken(token);
    setActive(Boolean(token.trim()));
    setToken('');
  }

  if (!required && !active) return null;
  return (
    <form onSubmit={submit} className="flex items-center gap-1.5" aria-label="Bearer authentication">
      <KeyRound className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
      <input
        type="password"
        value={token}
        onChange={(event) => setToken(event.target.value)}
        placeholder={active ? 'Authenticated · replace token' : 'Bearer token'}
        aria-label="Bearer token"
        className="w-40 rounded border border-line bg-canvas px-2 py-1 font-mono text-[11px] outline-none focus:border-accent"
      />
      <button type="submit" className="rounded border border-line bg-elevated px-2 py-1 text-[11px]">
        Set
      </button>
    </form>
  );
}

function AppBody() {
  const [page, setPage] = useState<PageId>(currentPage);
  const [backend, setBackend] = useState<BackendState>({ kind: 'loading' });
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [userPinnedRun, setUserPinnedRun] = useState(false);
  const queryClient = useQueryClient();

  const runs = useRuns();
  const repositories = useRepositories();
  const detail = useRunDetail(selectedRunId);
  const rerun = useMutation({
    mutationFn: (repositoryId: string) => rerunAnalysis(repositoryId),
    onSuccess: (run) => {
      setSelectedRunId(run.id);
      setUserPinnedRun(true);
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
      void queryClient.invalidateQueries({ queryKey: ['run'] });
    },
  });

  useEffect(() => {
    const onHashChange = () => setPage(currentPage());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    Promise.all([fetchHealth(controller.signal), fetchConfigSummary(controller.signal)])
      .then(([health, config]) => {
        if (active) setBackend({ kind: 'ready', health, config });
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setBackend({
            kind: 'error',
            message: error instanceof Error ? error.message : 'Unknown error',
          });
        }
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  useEffect(() => {
    if (userPinnedRun || !runs.data || runs.data.length === 0) return;
    const firstSucceeded = runs.data.find((run) => run.status === 'succeeded');
    const candidate = firstSucceeded?.id ?? runs.data[0].id;
    setSelectedRunId((current) => current ?? candidate);
  }, [runs.data, userPinnedRun]);

  function navigate(next: PageId) {
    window.location.hash = `#/${next}`;
    setPage(next);
  }

  function selectRun(runId: string) {
    setSelectedRunId(runId);
    setUserPinnedRun(true);
  }

  function onAnalysisStarted(run: RunSummary) {
    setSelectedRunId(run.id);
    setUserPinnedRun(true);
    void queryClient.invalidateQueries({ queryKey: ['run', run.id] });
  }

  const runError = detail.isError ? detail.error.message : null;
  const activeRun = runs.data?.find((run) => run.id === selectedRunId) ?? null;
  const authEnabled = backend.kind === 'ready' && (backend.config?.auth_enabled ?? false);

  return (
    <div className="min-h-screen bg-canvas text-slate-100">
      <header className="border-b border-line bg-surface/60">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-6 py-3">
          <div className="flex items-center gap-3">
            <GitBranch className="h-6 w-6 text-accent" aria-hidden="true" />
            <div>
              <h1 className="text-lg font-semibold tracking-tight">CodeDNA</h1>
              <p className="text-xs text-muted">Repository Intelligence Platform</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {activeRun && (
              <span className="rounded border border-line bg-elevated px-2.5 py-1 font-mono text-[11px] text-muted">
                run {activeRun.id.slice(0, 8)} · {activeRun.status}
              </span>
            )}
            <AuthControl required={authEnabled} />
          </div>
        </div>
        <nav aria-label="Main navigation" className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = page === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => navigate(item.id)}
                aria-current={active ? 'page' : undefined}
                className={`flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 py-2.5 text-xs font-medium transition ${
                  active
                    ? 'border-accent text-accent'
                    : 'border-transparent text-muted hover:text-slate-100'
                }`}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {item.label}
              </button>
            );
          })}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-8">
        {page === 'overview' && (
          <OverviewPage
            backend={backend}
            runs={runs.data ?? []}
            repositories={repositories.data ?? []}
            activeRunId={selectedRunId}
            summary={detail.data?.summary.summary}
            warnings={detail.data?.summary.warnings ?? []}
            error={runError}
            onSelectRun={selectRun}
            onAnalysisStarted={onAnalysisStarted}
            onRerun={(id) => rerun.mutate(id)}
          />
        )}
        {page === 'explorer' && <ExplorerPage runId={selectedRunId} detail={detail.data} />}
        {page === 'graph' && <GraphPage runId={selectedRunId} />}
        {page === 'timeline' && <TimelinePage runId={selectedRunId} />}
        {page === 'risk' && <RiskPage detail={detail.data} />}
        {page === 'predictions' && (
          <PredictionsPage experiment={detail.data?.ml_experiment} />
        )}
        {page === 'reports' && <ReportsPage runId={selectedRunId} detail={detail.data} />}
      </main>

      <footer className="border-t border-line py-4 text-center font-mono text-[11px] text-muted">
        CodeDNA · Evidence-backed repository intelligence · experimental ML clearly separated
      </footer>
    </div>
  );
}

function CodeDNAApp() {
  const [queryClient] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 10_000 } } }),
  );
  return (
    <QueryClientProvider client={queryClient}>
      <AppBody />
    </QueryClientProvider>
  );
}

export default function App() {
  return <CodeDNAApp />;
}
