import type { ReactNode } from 'react';
import { AlertTriangle, Loader2 } from 'lucide-react';
import type { RunStatus } from '../lib/api';

export function Card({
  children,
  className = '',
  title,
  subtitle,
  action,
}: {
  children: ReactNode;
  className?: string;
  title?: string;
  subtitle?: string;
  action?: ReactNode;
}) {
  return (
    <section className={`rounded-lg border border-line bg-surface p-5 ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-sm font-semibold text-slate-100">{title}</h2>}
            {subtitle && <p className="mt-1 text-xs text-muted">{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="max-w-3xl text-sm leading-relaxed text-muted">{description}</p>
      </div>
      {action}
    </div>
  );
}

export function MetricTile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-md border border-line bg-elevated px-4 py-3">
      <p className="text-[11px] uppercase tracking-wider text-muted">{label}</p>
      <p className="mt-1 font-mono text-xl text-slate-100">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </div>
  );
}

const STATUS_STYLES: Record<string, string> = {
  succeeded: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  evaluated: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  running: 'border-sky-500/40 bg-sky-500/10 text-sky-300',
  queued: 'border-sky-500/40 bg-sky-500/10 text-sky-300',
  failed: 'border-rose-500/40 bg-rose-500/10 text-rose-300',
  insufficient_data: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
  low: 'border-slate-500/40 bg-slate-500/10 text-slate-300',
  medium: 'border-sky-500/40 bg-sky-500/10 text-sky-300',
  high: 'border-orange-500/40 bg-orange-500/10 text-orange-300',
  critical: 'border-rose-500/40 bg-rose-500/10 text-rose-300',
};

export function Badge({ value }: { value: string | null | undefined }) {
  if (!value) return <span className="text-muted">—</span>;
  const style = STATUS_STYLES[value.toLowerCase()] ?? 'border-line bg-elevated text-muted';
  return (
    <span className={`inline-block rounded border px-2 py-0.5 font-mono text-[11px] ${style}`}>
      {value.replaceAll('_', ' ')}
    </span>
  );
}

export function RunStatusBadge({ status }: { status: RunStatus }) {
  return <Badge value={status} />;
}

export function LoadingState({ message = 'Loading analysis data…' }: { message?: string }) {
  return (
    <div className="flex items-center gap-2 rounded-lg border border-line bg-surface p-5 text-sm text-muted" role="status">
      <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-5" role="alert">
      <div className="flex items-center gap-2 text-sm font-semibold text-rose-300">
        <AlertTriangle className="h-4 w-4" aria-hidden="true" />
        <span>Request failed</span>
      </div>
      <p className="mt-1 font-mono text-xs text-rose-200/80">{message}</p>
    </div>
  );
}

export function EmptyState({ title, message }: { title: string; message: string }) {
  return (
    <div className="rounded-lg border border-dashed border-line bg-surface/50 p-8 text-center">
      <p className="text-sm font-medium text-slate-200">{title}</p>
      <p className="mx-auto mt-1 max-w-xl text-xs leading-relaxed text-muted">{message}</p>
    </div>
  );
}

export function Notice({
  children,
  tone = 'info',
}: {
  children: ReactNode;
  tone?: 'info' | 'warning';
}) {
  const style =
    tone === 'warning'
      ? 'border-amber-500/40 bg-amber-500/10 text-amber-200'
      : 'border-sky-500/30 bg-sky-500/10 text-sky-200';
  return <div className={`rounded-md border px-4 py-3 text-xs leading-relaxed ${style}`}>{children}</div>;
}

export function KeyValue({ items }: { items: [string, string][] }) {
  return (
    <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt className="text-[11px] uppercase tracking-wider text-muted">{label}</dt>
          <dd className="mt-0.5 break-all font-mono text-xs text-slate-200">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function WarningList({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null;
  return (
    <Notice tone="warning">
      <p className="font-semibold">Analysis warnings</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-4">
        {warnings.map((warning, index) => (
          <li key={`${index}-${warning.slice(0, 24)}`}>{warning}</li>
        ))}
      </ul>
    </Notice>
  );
}
