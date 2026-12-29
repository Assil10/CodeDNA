import { useQuery } from '@tanstack/react-query';
import {
  fetchRepositories,
  getCommits,
  getGraph,
  getReportJson,
  getRun,
  listRuns,
  type Commit,
  type CytoscapeGraph,
  type RunDetail,
  type RunSummary,
  type TypedGraph,
} from '../lib/api';

const QUERY_DEFAULTS = { retry: false, staleTime: 10_000 } as const;

function pollWhileActive(run: RunDetail | undefined): number | false {
  return run && (run.summary.status === 'queued' || run.summary.status === 'running')
    ? 2000
    : false;
}

export function useRuns() {
  return useQuery<RunSummary[]>({
    queryKey: ['runs'],
    queryFn: ({ signal }) => listRuns(signal),
    ...QUERY_DEFAULTS,
    refetchInterval: (query) =>
      query.state.data?.some((run) => run.status === 'queued' || run.status === 'running')
        ? 2000
        : false,
  });
}

export function useRepositories() {
  return useQuery({
    queryKey: ['repositories'],
    queryFn: ({ signal }) => fetchRepositories(signal),
    ...QUERY_DEFAULTS,
  });
}

export function useRunDetail(runId: string | null) {
  return useQuery<RunDetail>({
    queryKey: ['run', runId],
    queryFn: ({ signal }) => getRun(runId as string, signal),
    enabled: Boolean(runId),
    ...QUERY_DEFAULTS,
    refetchInterval: (query) => pollWhileActive(query.state.data),
  });
}

export function useCommits(runId: string | null) {
  return useQuery<Commit[]>({
    queryKey: ['commits', runId],
    queryFn: ({ signal }) => getCommits(runId as string, 200, 0, signal),
    enabled: Boolean(runId),
    ...QUERY_DEFAULTS,
  });
}

export function useCytoscapeGraph(runId: string | null, level: 'file' | 'package') {
  return useQuery<CytoscapeGraph>({
    queryKey: ['graph', runId, level, 'cytoscape'],
    queryFn: ({ signal }) => getGraph<CytoscapeGraph>(runId as string, level, 'cytoscape', signal),
    enabled: Boolean(runId),
    ...QUERY_DEFAULTS,
  });
}

export function useTypedGraph(runId: string | null, level: 'file' | 'package') {
  return useQuery<TypedGraph>({
    queryKey: ['graph', runId, level, 'typed'],
    queryFn: ({ signal }) => getGraph<TypedGraph>(runId as string, level, 'typed', signal),
    enabled: Boolean(runId),
    ...QUERY_DEFAULTS,
  });
}

export function useReportJson(runId: string | null) {
  return useQuery<Record<string, unknown>>({
    queryKey: ['report', runId],
    queryFn: ({ signal }) => getReportJson<Record<string, unknown>>(runId as string, signal),
    enabled: Boolean(runId),
    ...QUERY_DEFAULTS,
  });
}
