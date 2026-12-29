import { useMemo, useState } from 'react';
import { edgeColor, CytoscapeGraphView } from '../components/CytoscapeGraphView';
import {
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  Notice,
  PageHeader,
  WarningList,
} from '../components/Ui';
import { useCytoscapeGraph, useTypedGraph } from '../hooks/useRunData';
import { decimal, integer, shortSha } from '../lib/format';

const EDGE_SEMANTICS: Record<string, string> = {
  imports: 'Statically confirmed import/require statement',
  contains: 'Structural containment (symbol in file, file in package)',
  calls: 'Inferred or statically confirmed call relationship',
  depends_on: 'Aggregated package-level dependency derived from imports',
  co_changes_with: 'Historical temporal coupling from repeated commits',
};

export function GraphPage({ runId }: { runId: string | null }) {
  const [level, setLevel] = useState<'file' | 'package'>('file');
  const graph = useCytoscapeGraph(runId, level);
  const typed = useTypedGraph(runId, level);

  const topNodes = useMemo(() => {
    const nodes = typed.data?.metrics?.nodes ?? {};
    return Object.entries(nodes)
      .sort((a, b) => b[1].coupling - a[1].coupling)
      .slice(0, 12);
  }, [typed.data]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Architecture graph"
        description="Explore relationship-typed file and package graphs. Edge kinds are never merged; dashed edges denote inferred relations."
        action={
          <div className="flex items-center gap-1 rounded border border-line bg-surface p-1">
            {(['file', 'package'] as const).map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setLevel(option)}
                aria-pressed={level === option}
                className={`rounded px-3 py-1 font-mono text-xs ${
                  level === option
                    ? 'bg-accent/15 text-accent'
                    : 'text-muted hover:text-slate-200'
                }`}
              >
                {option}
              </button>
            ))}
          </div>
        }
      />

      <Card
        title="Graph canvas"
        subtitle={
          graph.data
            ? `${graph.data.metadata.node_count} nodes · ${graph.data.metadata.edge_count} edges · commit ${shortSha(graph.data.metadata.commit_sha)} · analysis edge: ${graph.data.metadata.analysis_edge_kind}`
            : 'Cytoscape.js rendering of the checksummed graph artifact'
        }
      >
        {!runId ? (
          <EmptyState title="No run selected" message="Select an analysis run first." />
        ) : graph.isLoading ? (
          <LoadingState message="Loading graph artifact…" />
        ) : graph.isError ? (
          <ErrorState message={graph.error.message} />
        ) : graph.data ? (
          <CytoscapeGraphView graph={graph.data} />
        ) : null}
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Edge semantics" subtitle="Each edge kind represents a distinct, non-interchangeable relation.">
          <div className="space-y-2 text-xs">
            {Object.entries(EDGE_SEMANTICS).map(([kind, meaning]) => (
              <div key={kind} className="flex items-start gap-2 rounded border border-line bg-elevated/40 px-3 py-2">
                <span
                  className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: edgeColor(kind) }}
                />
                <div>
                  <span className="font-mono text-slate-100">{kind}</span>
                  <p className="text-muted">{meaning}</p>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-3">
            <WarningList warnings={typed.data?.warnings ?? graph.data?.metadata.warnings ?? []} />
          </div>
        </Card>

        <Card
          title="Cycles and edge-scoped metrics"
          subtitle="Cycles are tagged by the edge kinds they contain; coupling and instability are measured on an explicit edge subset."
        >
          {typed.isLoading && <LoadingState message="Loading typed graph…" />}
          {typed.isError && <ErrorState message={typed.error.message} />}
          {typed.data && (
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-3 gap-2">
                <div className="rounded border border-line bg-elevated px-3 py-2">
                  <p className="text-[10px] uppercase text-muted">Cycles</p>
                  <p className="font-mono text-lg">{integer(typed.data.metrics?.cycles.length)}</p>
                </div>
                <div className="rounded border border-line bg-elevated px-3 py-2">
                  <p className="text-[10px] uppercase text-muted">Total edges</p>
                  <p className="font-mono text-lg">
                    {integer(typed.data.metrics?.total_edges)}
                  </p>
                </div>
                <div className="rounded border border-line bg-elevated px-3 py-2">
                  <p className="text-[10px] uppercase text-muted">Max instability</p>
                  <p className="font-mono text-lg">
                    {decimal(typed.data.metrics?.max_instability)}
                  </p>
                </div>
              </div>
              {(typed.data.metrics?.cycles.length ?? 0) === 0 ? (
                <Notice>No directed cycles detected on the analysis edge kind.</Notice>
              ) : (
                <ul className="space-y-1.5">
                  {typed.data.metrics?.cycles.slice(0, 8).map((cycle, index) => (
                    <li key={`${cycle.nodes.join('>')}-${index}`} className="rounded border border-amber-500/30 bg-amber-500/5 px-3 py-2">
                      <span className="font-mono text-[10px] text-amber-300">
                        [{cycle.edge_kinds.join(', ')}]
                      </span>
                      <p className="mt-1 break-all font-mono text-[11px] text-slate-200">
                        {cycle.nodes.join(' → ')}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
              {topNodes.length > 0 && (
                <div className="pt-2">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                    Highest coupling nodes
                  </p>
                  <table className="mt-2 w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-line text-muted">
                      <tr>
                        <th className="py-1 pr-2">Node</th>
                        <th className="py-1 pr-2 text-right">Coupling</th>
                        <th className="py-1 pr-2 text-right">Instability</th>
                        <th className="py-1 text-right">PageRank</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line/50">
                      {topNodes.map(([id, metrics]) => (
                        <tr key={id}>
                          <td className="py-1 pr-2 text-slate-200">{id}</td>
                          <td className="py-1 pr-2 text-right">{integer(metrics.coupling)}</td>
                          <td className="py-1 pr-2 text-right">{decimal(metrics.instability)}</td>
                          <td className="py-1 text-right">{decimal(metrics.pagerank)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
