import { useMemo } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { Commit } from '../lib/api';
import { dateTime, integer, shortSha } from '../lib/format';
import { useCommits } from '../hooks/useRunData';
import { Card, EmptyState, ErrorState, LoadingState, PageHeader } from '../components/Ui';

interface TimelinePoint {
  sha: string;
  label: string;
  date: string;
  author: string;
  message: string;
  insertions: number;
  deletions: number;
  churn: number;
  files: number;
  cumulative_churn: number;
}

function toTimeline(commits: Commit[]): TimelinePoint[] {
  const chronological = [...commits].reverse();
  let cumulative = 0;
  return chronological.map((commit) => {
    const insertions = commit.changes.reduce((sum, change) => sum + change.insertions, 0);
    const deletions = commit.changes.reduce((sum, change) => sum + change.deletions, 0);
    const churn = insertions + deletions;
    cumulative += churn;
    return {
      sha: commit.sha,
      label: shortSha(commit.sha),
      date: commit.author_date,
      author: commit.author_name,
      message: commit.message.split('\n')[0],
      insertions,
      deletions,
      churn,
      files: commit.changes.length,
      cumulative_churn: cumulative,
    };
  });
}

const AXIS_STYLE = { stroke: '#94a3b8', fontSize: 11 };
const TOOLTIP_STYLE = {
  backgroundColor: '#111c30',
  border: '1px solid #24344f',
  borderRadius: 6,
  fontSize: 12,
  color: '#e2e8f0',
};

export function TimelinePage({ runId }: { runId: string | null }) {
  const commits = useCommits(runId);
  const points = useMemo(() => toTimeline(commits.data ?? []), [commits.data]);
  const contributors = useMemo(() => {
    const counts = new Map<string, number>();
    for (const commit of commits.data ?? []) {
      counts.set(commit.author_email, (counts.get(commit.author_email) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10);
  }, [commits.data]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Evolution timeline"
        description="Chronological view of first-parent changes per commit, cumulative churn, and contributor distribution derived from Git history."
      />

      {!runId ? (
        <EmptyState title="No run selected" message="Select an analysis run first." />
      ) : commits.isLoading ? (
        <LoadingState message="Loading commit timeline…" />
      ) : commits.isError ? (
        <ErrorState message={commits.error.message} />
      ) : points.length === 0 ? (
        <EmptyState title="No history available" message="No commits were extracted for this run." />
      ) : (
        <>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Insertions and deletions per commit" subtitle="Chronological order (oldest → newest).">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={points} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
                    <CartesianGrid stroke="#24344f" strokeDasharray="3 3" />
                    <XAxis dataKey="label" tick={AXIS_STYLE} interval="preserveStartEnd" />
                    <YAxis tick={AXIS_STYLE} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="insertions" stackId="a" fill="#34d399" />
                    <Bar dataKey="deletions" stackId="a" fill="#fb7185" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Cumulative churn" subtitle="Running total of first-parent insertions + deletions.">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
                    <CartesianGrid stroke="#24344f" strokeDasharray="3 3" />
                    <XAxis dataKey="label" tick={AXIS_STYLE} interval="preserveStartEnd" />
                    <YAxis tick={AXIS_STYLE} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Area
                      type="monotone"
                      dataKey="cumulative_churn"
                      stroke="#38bdf8"
                      fill="#38bdf8"
                      fillOpacity={0.2}
                      name="Cumulative churn"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <div className="grid gap-5 lg:grid-cols-3">
            <Card title="Contributor distribution" subtitle="Commit counts by author email (coarse identity proxy)." className="lg:col-span-1">
              <div className="space-y-2 text-xs">
                {contributors.map(([email, count]) => (
                  <div key={email} className="flex items-center justify-between gap-2 rounded border border-line bg-elevated/40 px-3 py-1.5">
                    <span className="truncate font-mono text-slate-200">{email}</span>
                    <span className="font-mono text-accent">{integer(count)}</span>
                  </div>
                ))}
              </div>
            </Card>

            <Card title="Commit sequence" subtitle="Newest first; click a commit to see exact change counts." className="lg:col-span-2">
              <div className="max-h-96 overflow-y-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 border-b border-line bg-surface text-[11px] uppercase tracking-wider text-muted">
                    <tr>
                      <th className="py-2 pr-2">Commit</th>
                      <th className="py-2 pr-2">Date</th>
                      <th className="py-2 pr-2">Author</th>
                      <th className="py-2 pr-2">Message</th>
                      <th className="py-2 pr-2 text-right">Files</th>
                      <th className="py-2 text-right">Churn</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line/60">
                    {[...points].reverse().map((point) => (
                      <tr key={point.sha} className="hover:bg-elevated/50">
                        <td className="py-1.5 pr-2 font-mono text-accent">{point.label}</td>
                        <td className="py-1.5 pr-2 text-muted">{dateTime(point.date)}</td>
                        <td className="py-1.5 pr-2 text-slate-200">{point.author}</td>
                        <td className="py-1.5 pr-2 text-muted">{point.message}</td>
                        <td className="py-1.5 pr-2 text-right font-mono">{integer(point.files)}</td>
                        <td className="py-1.5 text-right font-mono">{integer(point.churn)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
