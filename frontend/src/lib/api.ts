/** Typed HTTP client for the CodeDNA backend. */

export interface HealthStatus {
  status: 'ok';
  service: string;
  version: string;
  environment: 'dev' | 'test' | 'prod';
}

export interface ConfigSummary {
  api_prefix: string;
  supported_languages: string[];
  max_repo_size_mb: number;
  max_commits_per_analysis: number;
  max_files_per_snapshot: number;
  clone_timeout_seconds: number;
  allowed_clone_hosts: string[];
  auth_enabled: boolean;
}

export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed';

export interface Repository {
  id: string;
  name: string;
  source_kind: string;
  head_sha: string | null;
  default_branch: string | null;
  is_shallow: boolean;
  created_at: string;
  updated_at: string;
  latest_run_id: string | null;
  latest_run_status: RunStatus | null;
}

export interface RunSummary {
  id: string;
  repository_id: string;
  commit_sha: string | null;
  status: RunStatus;
  started_at: string | null;
  finished_at: string | null;
  error_message: string | null;
  warnings: string[];
  summary: Record<string, unknown>;
}

export interface FileMetric {
  path: string;
  change_count: number;
  insertions: number;
  deletions: number;
  churn: number;
  unique_contributors: number;
  is_alive: boolean;
  complexity: number | null;
  function_count: number | null;
  sloc: number | null;
  fan_in: number;
  fan_out: number;
  aliases: string[];
}

export interface CoChange {
  source: string;
  target: string;
  co_change_count: number;
  jaccard: number;
  confidence: number;
  first_commit_sha: string;
  last_commit_sha: string;
}

export interface EvidenceItem {
  kind: string;
  reference: string;
  detail: string;
  date: string | null;
}

export interface GroundedExplanation {
  subject: string;
  kind: string;
  summary: string;
  formula: string | null;
  assumptions: string[];
  evidence_lines: { kind: string; reference: string; detail: string }[];
  suggested_investigation: string | null;
  confidence_note: string;
  limitations: string[];
  grounded_in: string[];
}

export interface Finding {
  id: string;
  category: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  target: string;
  score: number;
  formula_version: string;
  formula: string;
  assumptions: string[];
  metrics: Record<string, string | number>;
  evidence: EvidenceItem[];
  explanation: string;
  suggested_investigation: string;
  confidence: number;
  evidence_completeness: number;
  limitations: string[];
  grounded_explanation: GroundedExplanation;
}

export interface MetricSummary {
  sample_count: number;
  positive_count: number;
  prevalence: number | null;
  pr_auc: number | null;
  roc_auc: number | null;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  brier_score: number | null;
  ece: number | null;
  decision_threshold: number;
  calibration_bins: {
    lower: number;
    upper: number;
    count: number;
    mean_predicted: number;
    observed_rate: number;
  }[];
  notes: string[];
}

export interface FoldEvaluation {
  fold_index: number;
  split_commit_index: number;
  purge_commits: number;
  train_rows: number;
  test_rows: number;
  train_date: string | null;
  test_first_date: string | null;
  test_last_date: string | null;
  metrics: MetricSummary;
  baseline_metrics: MetricSummary;
}

export interface FeatureAttribution {
  feature: string;
  value: number;
  contribution: number;
  note: string;
}

export interface Prediction {
  path: string;
  probability: number;
  model: string;
  explanation_method: string;
  baseline_log_odds: number;
  feature_attributions: FeatureAttribution[];
  limitations: string[];
}

export interface MLExperiment {
  status: 'evaluated' | 'insufficient_data';
  ml_version: string;
  insufficient_reason: string | null;
  window: {
    lookback_commits: number;
    gap_commits: number;
    horizon_commits: number;
    min_history_commits: number;
    min_positive_samples: number;
    min_negative_samples: number;
    min_fold_test_rows: number;
    min_validation_lift: number;
    n_folds: number;
  };
  dataset: {
    rows: number;
    positive_rows: number;
    negative_rows: number;
    active_commit_boundaries: number;
    tracked_paths: number;
    first_commit_date: string | null;
    last_commit_date: string | null;
    excluded_trailing_rows: number;
    feature_names: string[];
    warnings: string[];
  };
  selected_model: string | null;
  decision_threshold: number | null;
  folds: FoldEvaluation[];
  validation_metrics: MetricSummary | null;
  held_out_metrics: MetricSummary | null;
  baseline_held_out_metrics: MetricSummary | null;
  candidate_results: {
    model: string;
    validation_pr_auc: number | null;
    held_out_pr_auc: number | null;
    beats_baseline_on_validation: boolean;
  }[];
  beats_baseline: boolean | null;
  predictions: Prediction[];
  warnings: string[];
  limitations: string[];
}

export interface ExperimentRead {
  experiment: MLExperiment;
  summary_explanation: GroundedExplanation;
  prediction_explanations: Record<string, GroundedExplanation>;
}

export interface Artifact {
  id: string;
  kind: string;
  relative_path: string;
  checksum_sha256: string;
  size_bytes: number;
  media_type: string;
}

export interface RunDetail {
  summary: RunSummary;
  file_metrics: FileMetric[];
  co_changes: CoChange[];
  findings: Finding[];
  ml_experiment: ExperimentRead | null;
  artifacts: Artifact[];
}

export interface FileChange {
  path: string;
  old_path: string | null;
  kind: string;
  insertions: number;
  deletions: number;
  is_binary: boolean;
}

export interface Commit {
  sha: string;
  parents: string[];
  author_name: string;
  author_email: string;
  author_date: string;
  committer_name: string;
  committer_email: string;
  committer_date: string;
  message: string;
  is_merge: boolean;
  changes: FileChange[];
}

export interface CytoscapeElement {
  group: 'nodes' | 'edges';
  data: {
    id: string;
    label?: string;
    kind?: string;
    module?: string | null;
    package?: string | null;
    language?: string | null;
    symbol_count?: number;
    cyclomatic?: number | null;
    source?: string;
    target?: string;
    relation?: string;
    weight?: number;
    evidence?: string | null;
  };
}

export interface CytoscapeGraph {
  elements: CytoscapeElement[];
  metadata: {
    commit_sha: string | null;
    aggregation: 'file' | 'package';
    analysis_edge_kind: string;
    edge_kinds: string[];
    node_count: number;
    edge_count: number;
    warnings: string[];
  };
}

export interface TypedGraph {
  commit_sha: string | null;
  aggregation: 'file' | 'package';
  analysis_edge_kind: string;
  nodes: {
    id: string;
    label: string;
    kind: string;
    module: string | null;
    package: string | null;
    language: string | null;
    symbol_count: number;
    complexity: { cyclomatic: number } | null;
  }[];
  edges: {
    id: string;
    source: string;
    target: string;
    kind: string;
    relation: string;
    weight: number;
    evidence: string | null;
  }[];
  file_to_package: Record<string, string>;
  warnings: string[];
  metrics: {
    edge_kinds: string[];
    total_edges: number;
    max_instability: number | null;
    cycles: { edge_kinds: string[]; nodes: string[]; size: number }[];
    nodes: Record<
      string,
      { fan_in: number; fan_out: number; coupling: number; instability: number; pagerank: number }
    >;
  } | null;
}

export interface AnalysisRequest {
  source: { kind: 'remote' | 'local'; value: string };
  branch?: string | null;
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';
let authToken: string | null = null;

/** Bearer token kept in memory only; never written to browser storage. */
export function setAuthToken(token: string | null): void {
  authToken = token && token.trim() ? token.trim() : null;
}

export function getAuthToken(): string | null {
  return authToken;
}

export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path}`;
}

async function parseError(response: Response, path: string): Promise<ApiError> {
  let message = `Backend returned HTTP ${response.status} for ${path}`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === 'string' && body.detail.trim()) {
      message = body.detail;
    } else if (Array.isArray(body.detail)) {
      message = body.detail
        .map((item: { msg?: string }) => item.msg ?? '')
        .filter(Boolean)
        .join('; ');
    }
  } catch {
    // Non-JSON error body; keep the status-based message.
  }
  return new ApiError(response.status, message);
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
  signal?: AbortSignal,
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...(init.body ? { 'Content-Type': 'application/json' } : {}),
    ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
  };
  const response = await fetch(apiUrl(path), { ...init, headers, signal });
  if (!response.ok) {
    throw await parseError(response, path);
  }
  return (await response.json()) as T;
}

function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return requestJson<T>(path, { method: 'GET' }, signal);
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthStatus> {
  return getJson<HealthStatus>('/api/v1/health', signal);
}

export function fetchConfigSummary(signal?: AbortSignal): Promise<ConfigSummary> {
  return getJson<ConfigSummary>('/api/v1/health/config', signal);
}

export function fetchRepositories(signal?: AbortSignal): Promise<Repository[]> {
  return getJson<Repository[]>('/api/v1/repositories', signal);
}

export function fetchRepository(id: string, signal?: AbortSignal): Promise<Repository> {
  return getJson<Repository>(`/api/v1/repositories/${encodeURIComponent(id)}`, signal);
}

export function startAnalysis(payload: AnalysisRequest): Promise<RunSummary> {
  return requestJson<RunSummary>('/api/v1/analyses', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function rerunAnalysis(
  repositoryId: string,
  branch?: string | null,
): Promise<RunSummary> {
  return requestJson<RunSummary>(
    `/api/v1/repositories/${encodeURIComponent(repositoryId)}/analyses`,
    { method: 'POST', body: JSON.stringify(branch ? { branch } : {}) },
  );
}

export function listRuns(signal?: AbortSignal): Promise<RunSummary[]> {
  return getJson<RunSummary[]>('/api/v1/runs', signal);
}

export function getRun(runId: string, signal?: AbortSignal): Promise<RunDetail> {
  return getJson<RunDetail>(`/api/v1/runs/${encodeURIComponent(runId)}`, signal);
}

export function getCommits(
  runId: string,
  limit = 200,
  offset = 0,
  signal?: AbortSignal,
): Promise<Commit[]> {
  return getJson<Commit[]>(
    `/api/v1/runs/${encodeURIComponent(runId)}/commits?limit=${limit}&offset=${offset}`,
    signal,
  );
}

export function getFindings(runId: string, signal?: AbortSignal): Promise<Finding[]> {
  return getJson<Finding[]>(`/api/v1/runs/${encodeURIComponent(runId)}/findings`, signal);
}

export function getPredictions(runId: string, signal?: AbortSignal): Promise<ExperimentRead | null> {
  return getJson<ExperimentRead | null>(
    `/api/v1/runs/${encodeURIComponent(runId)}/predictions`,
    signal,
  );
}

export function getGraph<T = CytoscapeGraph>(
  runId: string,
  level: 'file' | 'package' = 'file',
  format: 'typed' | 'cytoscape' = 'cytoscape',
  signal?: AbortSignal,
): Promise<T> {
  return getJson<T>(
    `/api/v1/runs/${encodeURIComponent(runId)}/graph?level=${level}&format=${format}`,
    signal,
  );
}

export function getReportJson<T = unknown>(runId: string, signal?: AbortSignal): Promise<T> {
  return getJson<T>(`/api/v1/runs/${encodeURIComponent(runId)}/report?format=json`, signal);
}

export async function getReportPdf(runId: string): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(apiUrl(`/api/v1/runs/${encodeURIComponent(runId)}/report?format=pdf`), {
    headers: authToken ? { Authorization: `Bearer ${authToken}` } : {},
  });
  if (!response.ok) {
    throw await parseError(response, 'report pdf');
  }
  const disposition = response.headers.get('Content-Disposition') ?? '';
  const match = /filename="([^"]+)"/.exec(disposition);
  return {
    blob: await response.blob(),
    filename: match?.[1] ?? `codena-report-${runId.slice(0, 8)}.pdf`,
  };
}
