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

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '';

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    signal,
  });

  if (!response.ok) {
    throw new Error(`Backend returned HTTP ${response.status} for ${path}`);
  }

  return (await response.json()) as T;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthStatus> {
  return getJson<HealthStatus>('/api/v1/health', signal);
}

export function fetchConfigSummary(signal?: AbortSignal): Promise<ConfigSummary> {
  return getJson<ConfigSummary>('/api/v1/health/config', signal);
}
