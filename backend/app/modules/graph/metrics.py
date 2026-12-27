"""Graph metrics and cycle detection computed over an explicit edge-kind subset."""

from __future__ import annotations

import networkx as nx

from app.modules.graph.models import (
    Cycle,
    EdgeKind,
    GraphMetrics,
    GraphSnapshot,
    NodeMetrics,
)


class GraphAnalytics:
    """Compute deterministic network metrics without conflating edge semantics."""

    @staticmethod
    def subgraph(
        snapshot: GraphSnapshot,
        edge_kinds: tuple[EdgeKind, ...] | None = None,
    ) -> nx.DiGraph:
        """Return a NetworkX digraph restricted to the requested edge kinds."""
        kinds = edge_kinds or (snapshot.analysis_edge_kind,)
        allowed = set(kinds)
        graph = nx.DiGraph()
        for node in snapshot.nodes:
            graph.add_node(node.id)
        for edge in snapshot.edges:
            if edge.kind in allowed:
                graph.add_edge(edge.source, edge.target, weight=edge.weight, kind=edge.kind)
        return graph

    @staticmethod
    def detect_cycles(
        snapshot: GraphSnapshot,
        edge_kinds: tuple[EdgeKind, ...] | None = None,
    ) -> tuple[Cycle, ...]:
        """Find strongly connected components of size >= 2 (or self-loops) for an edge subset."""
        kinds = edge_kinds or (snapshot.analysis_edge_kind,)
        graph = GraphAnalytics.subgraph(snapshot, kinds)
        cycles: list[Cycle] = []
        for component in nx.strongly_connected_components(graph):
            if len(component) > 1:
                cycles.append(
                    Cycle(edge_kinds=kinds, nodes=tuple(sorted(component)), size=len(component))
                )
            elif len(component) == 1:
                node = next(iter(component))
                if graph.has_edge(node, node):
                    cycles.append(Cycle(edge_kinds=kinds, nodes=(node,), size=1))
        return tuple(sorted(cycles, key=lambda cycle: (-cycle.size, cycle.nodes)))

    @staticmethod
    def compute_metrics(
        snapshot: GraphSnapshot,
        edge_kinds: tuple[EdgeKind, ...] | None = None,
    ) -> GraphMetrics:
        """Compute fan-in/out, coupling, instability, betweenness, PageRank, and cycles.

        Fan-in/out count distinct edges of the selected kinds between graph nodes.
        Instability is `fan_out / (fan_in + fan_out)` (0 for isolated nodes), following
        Robert Martin's instability metric. Betweenness and PageRank are computed on the
        same edge-kind subgraph, with edge weights used only for PageRank.
        """
        kinds = edge_kinds or (snapshot.analysis_edge_kind,)
        graph = GraphAnalytics.subgraph(snapshot, kinds)
        betweenness = nx.betweenness_centrality(graph, normalized=True) if graph.nodes else {}
        if graph.nodes:
            pagerank = (
                nx.pagerank(graph, weight="weight")
                if graph.number_of_edges() > 0
                else {node: 1.0 / graph.number_of_nodes() for node in graph.nodes}
            )
        else:
            pagerank = {}

        node_metrics: dict[str, NodeMetrics] = {}
        for node_id in sorted(graph.nodes):
            fan_in = int(graph.in_degree(node_id))
            fan_out = int(graph.out_degree(node_id))
            coupling = fan_in + fan_out
            node_metrics[node_id] = NodeMetrics(
                node_id=node_id,
                edge_kinds=kinds,
                fan_in=fan_in,
                fan_out=fan_out,
                coupling=coupling,
                instability=fan_out / coupling if coupling else 0.0,
                betweenness_centrality=float(betweenness.get(node_id, 0.0)),
                pagerank=float(pagerank.get(node_id, 0.0)),
            )

        cycles = GraphAnalytics.detect_cycles(snapshot, kinds)
        instabilities = [item.instability for item in node_metrics.values()]
        return GraphMetrics(
            edge_kinds=kinds,
            nodes=node_metrics,
            cycles=cycles,
            total_edges=int(graph.number_of_edges()),
            max_instability=max(instabilities) if instabilities else None,
        )
