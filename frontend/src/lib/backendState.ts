import type { ConfigSummary, HealthStatus } from './api';

export type BackendState =
  | { kind: 'loading' }
  | { kind: 'ready'; health: HealthStatus; config: ConfigSummary | null }
  | { kind: 'error'; message: string };
