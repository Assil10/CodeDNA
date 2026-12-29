import { useEffect, useMemo, useRef, useState } from 'react';
import cytoscape, { type Core } from 'cytoscape';
import type { CytoscapeElement, CytoscapeGraph } from '../lib/api';
import { Notice } from './Ui';

const EDGE_COLORS: Record<string, string> = {
  imports: '#38bdf8',
  contains: '#94a3b8',
  calls: '#a78bfa',
  depends_on: '#34d399',
  co_changes_with: '#fbbf24',
};

const KIND_COLOR = (kind: string | undefined): string =>
  (kind && EDGE_COLORS[kind]) ?? '#64748b';

export function edgeColor(kind: string | undefined): string {
  return KIND_COLOR(kind);
}

interface SelectedInfo {
  group: string;
  data: CytoscapeElement['data'];
}

export function CytoscapeGraphView({ graph }: { graph: CytoscapeGraph }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<Core | null>(null);
  const [visibleKinds, setVisibleKinds] = useState<string[]>(graph.metadata.edge_kinds);
  const [layout, setLayout] = useState<'breadthfirst' | 'cose' | 'circle'>('breadthfirst');
  const [selected, setSelected] = useState<SelectedInfo | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);

  const availableKinds = useMemo(() => graph.metadata.edge_kinds, [graph]);

  useEffect(() => {
    setVisibleKinds(availableKinds);
    setSelected(null);
  }, [availableKinds, graph]);

  const elements = useMemo(() => {
    const active = new Set(visibleKinds);
    const nodes = graph.elements.filter((el) => el.group === 'nodes');
    const edges = graph.elements.filter(
      (el) => el.group === 'edges' && active.has(el.data.kind ?? ''),
    );
    const connected = new Set<string>();
    for (const edge of edges) {
      if (edge.data.source) connected.add(edge.data.source);
      if (edge.data.target) connected.add(edge.data.target);
    }
    return [...nodes.filter((node) => connected.has(node.data.id)), ...edges];
  }, [graph, visibleKinds]);

  useEffect(() => {
    if (!containerRef.current) return;
    try {
      const cy = cytoscape({
        container: containerRef.current,
        elements: elements.map((el) => ({ group: el.group, data: { ...el.data } })),
        layout: { name: layout, directed: true, padding: 30 },
        minZoom: 0.2,
        maxZoom: 2.5,
        style: [
          {
            selector: 'node',
            style: {
              label: 'data(label)',
              'background-color': '#1e3a5f',
              'border-color': '#38bdf8',
              'border-width': 1.5,
              color: '#e2e8f0',
              'font-size': 10,
              'text-valign': 'bottom',
              'text-margin-y': 5,
              width: 22,
              height: 22,
            },
          },
          {
            selector: 'edge',
            style: {
              width: 1.5,
              'line-color': 'data(kindColor)',
              'target-arrow-color': 'data(kindColor)',
              'target-arrow-shape': 'triangle',
              'curve-style': 'bezier',
              opacity: 0.8,
            },
          },
          {
            selector: 'edge[relation = "inferred"]',
            style: { 'line-style': 'dashed' },
          },
          {
            selector: ':selected',
            style: { 'border-color': '#fbbf24', 'border-width': 3 },
          },
        ],
      });
      cy.style()
        .selector('edge')
        .style({
          'line-color': (element) => KIND_COLOR(element.data('kind')),
          'target-arrow-color': (element) => KIND_COLOR(element.data('kind')),
        })
        .update();
      cy.on('tap', 'node, edge', (event) => {
        const target = event.target;
        setSelected({ group: target.group(), data: { ...target.data() } });
      });
      cy.on('tap', (event) => {
        if (event.target === cy) setSelected(null);
      });
      cyRef.current = cy;
      setRenderError(null);
      return () => {
        cy.destroy();
        cyRef.current = null;
      };
    } catch (error) {
      setRenderError(error instanceof Error ? error.message : 'Graph renderer unavailable');
      return undefined;
    }
  }, [elements, layout]);

  function toggleKind(kind: string) {
    setVisibleKinds((current) =>
      current.includes(kind) ? current.filter((item) => item !== kind) : [...current, kind],
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-muted">Edge kinds:</span>
        {availableKinds.length === 0 && <span className="text-xs text-muted">none</span>}
        {availableKinds.map((kind) => {
          const active = visibleKinds.includes(kind);
          return (
            <button
              key={kind}
              type="button"
              onClick={() => toggleKind(kind)}
              aria-pressed={active}
              className={`rounded border px-2 py-1 font-mono text-[11px] transition ${
                active ? 'bg-elevated text-slate-100' : 'border-line/60 bg-canvas text-muted opacity-60'
              }`}
              style={{ borderColor: active ? edgeColor(kind) : undefined }}
            >
              <span
                className="mr-1.5 inline-block h-2 w-2 rounded-full align-middle"
                style={{ backgroundColor: edgeColor(kind) }}
              />
              {kind}
            </button>
          );
        })}
        <div className="ml-auto flex items-center gap-1">
          {(['breadthfirst', 'cose', 'circle'] as const).map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => setLayout(option)}
              aria-pressed={layout === option}
              className={`rounded border px-2 py-1 font-mono text-[11px] ${
                layout === option
                  ? 'border-accent/50 bg-accent/10 text-accent'
                  : 'border-line bg-elevated text-muted'
              }`}
            >
              {option}
            </button>
          ))}
        </div>
      </div>

      <div className="relative h-[520px] overflow-hidden rounded-md border border-line bg-canvas">
        <div ref={containerRef} className="h-full w-full" role="img" aria-label="Architectural graph" />
        {elements.length === 0 && (
          <p className="pointer-events-none absolute inset-0 flex items-center justify-center text-sm text-muted">
            No edges match the selected edge kinds.
          </p>
        )}
      </div>

      {renderError && <Notice tone="warning">Graph renderer failed: {renderError}</Notice>}

      {selected && (
        <div className="rounded-md border border-line bg-elevated p-3 font-mono text-xs">
          <p className="font-semibold text-accent">
            Selected {selected.group}: {selected.data.label ?? selected.data.id}
          </p>
          <pre className="mt-2 overflow-x-auto text-[11px] text-slate-300">
            {JSON.stringify(selected.data, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
