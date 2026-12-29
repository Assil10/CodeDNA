import { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { RunDetail } from '../lib/api';
import { dateTime, decimal, integer, percent, shortSha } from '../lib/format';
import { useCommits } from '../hooks/useRunData';
import { Card, EmptyState, ErrorState, LoadingState, PageHeader } from '../components/Ui';

type SortKey = 'churn' | 'change_count' | 'complexity' | 'fan_in' | 'fan_out';

export function ExplorerPage({ runId, detail }: { runId: string | null; detail?: RunDetail }) {
  const [query, setQuery] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('churn');
  const [expandedCommit, setExpandedCommit] = useState<string | null>(null);
  const commits = useCommits(runId);

  const files = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const filtered = (detail?.file_metrics ?? []).filter(
      (item) =>
        !needle ||
        item.path.toLowerCase().includes(needle) ||
        item.aliases.some((alias) => alias.toLowerCase().includes(needle)),
    );
    return [...filtered].sort((a, b) => (b[sortKey] ?? -1) - (a[sortKey] ?? -1));
  }, [detail, query, sortKey]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Explorer"
        description="Inspect per-file churn, static complexity, graph coupling, co-change coupling, and the underlying first-parent commit changes."
      />

      <Card
        title="File metrics"
        subtitle="Churn and contributor counts are rename-aware; complexity is the maximum McCabe complexity of functions in the file."
        action={
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Filter path or alias…"
              aria-label="Filter file metrics"
              className="rounded border border-line bg-canvas px-3 py-1.5 font-mono text-xs outline-none focus:border-accent"
            />
            <select
              value={sortKey}
              onChange={(event) => setSortKey(event.target.value as SortKey)}
              aria-label="Sort file metrics"
              className="rounded border border-line bg-canvas px-2 py-1.5 text-xs text-slate-200"
            >
              <option value="churn">Sort: churn</option>
              <option value="change_count">Sort: changes</option>
              <option value="complexity">Sort: complexity</option>
              <option value="fan_in">Sort: fan-in</option>
              <option value="fan_out">Sort: fan-out</option>
            </select>
          </div>
        }
      >
        {!detail ? (
          <EmptyState title="No run selected" message="Select a succeeded analysis run first." />
        ) : files.length === 0 ? (
          <EmptyState title="No matching files" message="Try a different path filter." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-[11px] uppercase tracking-wider text-muted">
                <tr>
                  <th className="py-2 pr-3">Path</th>
                  <th className="py-2 pr-3 text-right">Changes</th>
                  <th className="py-2 pr-3 text-right">Churn</th>
                  <th className="py-2 pr-3 text-right">Contributors</th>
                  <th className="py-2 pr-3 text-right">Complexity</th>
                  <th className="py-2 pr-3 text-right">SLOC</th>
                  <th className="py-2 pr-3 text-right">Fan-in</th>
                  <th className="py-2 text-right">Fan-out</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {files.map((file) => (
                  <tr key={file.path} className="hover:bg-elevated/50">
                    <td className="py-2 pr-3">
                      <p className="font-mono text-slate-100">{file.path}</p>
                      {file.aliases.length > 0 && (
                        <p className="text-[10px] text-muted">
                          aliases: {file.aliases.join(', ')}
                        </p>
                      )}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono">{integer(file.change_count)}</td>
                    <td className="py-2 pr-3 text-right font-mono">{integer(file.churn)}</td>
                    <td className="py-2 pr-3 text-right font-mono">
                      {integer(file.unique_contributors)}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono">
                      {decimal(file.complexity, 0)}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono">{integer(file.sloc)}</td>
                    <td className="py-2 pr-3 text-right font-mono">{integer(file.fan_in)}</td>
                    <td className="py-2 text-right font-mono">{integer(file.fan_out)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card
        title="Temporal co-change coupling"
        subtitle="Pairs of files repeatedly modified in the same first-parent commits; jaccard and confidence describe overlap strength."
      >
        {(detail?.co_changes.length ?? 0) === 0 ? (
          <EmptyState
            title="No co-change pairs"
            message="No pair of files changed together often enough to exceed the co-change threshold."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-[11px] uppercase tracking-wider text-muted">
                <tr>
                  <th className="py-2 pr-3">Source</th>
                  <th className="py-2 pr-3">Target</th>
                  <th className="py-2 pr-3 text-right">Co-changes</th>
                  <th className="py-2 pr-3 text-right">Jaccard</th>
                  <th className="py-2 text-right">Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {detail?.co_changes.map((pair) => (
                  <tr key={`${pair.source}|${pair.target}`} className="hover:bg-elevated/50">
                    <td className="py-2 pr-3 font-mono text-slate-100">{pair.source}</td>
                    <td className="py-2 pr-3 font-mono text-slate-100">{pair.target}</td>
                    <td className="py-2 pr-3 text-right font-mono">{integer(pair.co_change_count)}</td>
                    <td className="py-2 pr-3 text-right font-mono">{percent(pair.jaccard)}</td>
                    <td className="py-2 text-right font-mono">{percent(pair.confidence)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Commit history" subtitle="First-parent file changes, newest first.">
        {commits.isLoading && <LoadingState message="Loading commits…" />}
        {commits.isError && <ErrorState message={commits.error.message} />}
        {commits.data && commits.data.length === 0 && (
          <EmptyState title="No commits" message="This repository has no analyzed commits." />
        )}
        <div className="space-y-2">
          {commits.data?.map((commit) => {
            const open = expandedCommit === commit.sha;
            return (
              <div key={commit.sha} className="rounded border border-line bg-elevated/40">
                <button
                  type="button"
                  onClick={() => setExpandedCommit(open ? null : commit.sha)}
                  aria-expanded={open}
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs hover:bg-elevated/70"
                >
                  {open ? (
                    <ChevronDown className="h-3.5 w-3.5 text-muted" aria-hidden="true" />
                  ) : (
                    <ChevronRight className="h-3.5 w-3.5 text-muted" aria-hidden="true" />
                  )}
                  <span className="font-mono text-accent">{shortSha(commit.sha)}</span>
                  <span className="truncate text-slate-200">
                    {commit.message.split('\n')[0]}
                  </span>
                  <span className="ml-auto shrink-0 text-[11px] text-muted">
                    {commit.author_name} · {dateTime(commit.author_date)}
                  </span>
                </button>
                {open && (
                  <div className="border-t border-line px-3 py-2 text-xs">
                    <p className="mb-2 font-mono text-[11px] text-muted">
                      {commit.sha} · merge={String(commit.is_merge)} · parents=
                      {commit.parents.map(shortSha).join(', ') || 'root'}
                    </p>
                    {commit.changes.length === 0 ? (
                      <p className="text-muted">No first-parent file changes.</p>
                    ) : (
                      <ul className="space-y-1">
                        {commit.changes.map((change, index) => (
                          <li
                            key={`${change.path}-${index}`}
                            className="flex flex-wrap items-center gap-2 font-mono text-[11px]"
                          >
                            <span className="w-16 text-muted">{change.kind}</span>
                            <span className="text-slate-200">{change.path}</span>
                            {change.old_path && (
                              <span className="text-muted">from {change.old_path}</span>
                            )}
                            <span className="ml-auto text-emerald-400">+{change.insertions}</span>
                            <span className="text-rose-400">-{change.deletions}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
}
