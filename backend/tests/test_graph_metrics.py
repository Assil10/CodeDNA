"""Unit tests for edge-kind-scoped cycles and network metrics."""

from __future__ import annotations

from app.modules.graph.builder import ArchitectureGraphBuilder
from app.modules.graph.metrics import GraphAnalytics
from app.modules.graph.models import EdgeKind, GraphEdge, GraphNode, GraphSnapshot, NodeKind
from app.modules.static_analysis.models import (
    AnalysisResult,
    ComplexityMetrics,
    ImportRecord,
    Language,
    ParsedFile,
    RelationConfidence,
)


def make_file(path: str, imports: list[str]) -> ParsedFile:
    return ParsedFile(
        path=path,
        module=path.removesuffix(".py").replace("/", "."),
        language=Language.PYTHON,
        imports=tuple(
            ImportRecord(
                from_module=target, raw_specifier=target, relation=RelationConfidence.CONFIRMED
            )
            for target in imports
        ),
        metrics=ComplexityMetrics(loc=5, sloc=4),
    )


def test_cycles_are_detected_only_for_requested_edge_kind() -> None:
    analysis = AnalysisResult(
        files=(
            make_file("pkg/a.py", ["pkg.b"]),
            make_file("pkg/b.py", ["pkg.a"]),
            make_file("pkg/c.py", ["pkg.a"]),
        )
    )
    snapshot = ArchitectureGraphBuilder().build_file_graph(analysis)

    import_cycles = GraphAnalytics.detect_cycles(snapshot, (EdgeKind.IMPORTS,))
    assert len(import_cycles) == 1
    assert import_cycles[0].nodes == ("pkg/a.py", "pkg/b.py")
    assert import_cycles[0].edge_kinds == (EdgeKind.IMPORTS,)
    assert GraphAnalytics.detect_cycles(snapshot, (EdgeKind.CONTAINS,)) == ()

    metrics = GraphAnalytics.compute_metrics(snapshot)
    assert metrics.edge_kinds == (EdgeKind.IMPORTS,)
    assert len(metrics.cycles) == 1
    assert metrics.total_edges == 3  # only imports, contains excluded


def test_self_loop_cycle_is_detected() -> None:
    snapshot = GraphSnapshot(
        nodes=(GraphNode(id="a.py", label="a.py", kind=NodeKind.FILE),),
        edges=(GraphEdge(id="self", source="a.py", target="a.py", kind=EdgeKind.IMPORTS),),
    )
    cycles = GraphAnalytics.detect_cycles(snapshot, (EdgeKind.IMPORTS,))
    assert len(cycles) == 1
    assert cycles[0].size == 1
    assert cycles[0].nodes == ("a.py",)


def test_instability_fan_in_fan_out_and_centrality() -> None:
    snapshot = GraphSnapshot(
        nodes=tuple(
            GraphNode(id=name, label=name, kind=NodeKind.FILE)
            for name in ("a.py", "b.py", "c.py", "isolated.py")
        ),
        edges=(
            GraphEdge(id="ab", source="a.py", target="b.py", kind=EdgeKind.IMPORTS),
            GraphEdge(id="bc", source="b.py", target="c.py", kind=EdgeKind.IMPORTS),
        ),
    )
    metrics = GraphAnalytics.compute_metrics(snapshot)
    a, b, c, isolated = (metrics.nodes[name] for name in ("a.py", "b.py", "c.py", "isolated.py"))

    assert (a.fan_in, a.fan_out) == (0, 1)
    assert a.instability == 1.0
    assert (b.fan_in, b.fan_out, b.coupling) == (1, 1, 2)
    assert b.instability == 0.5
    assert (c.fan_in, c.fan_out) == (1, 0)
    assert c.instability == 0.0
    assert isolated.coupling == 0
    assert isolated.instability == 0.0
    assert b.betweenness_centrality > c.betweenness_centrality
    assert metrics.max_instability == 1.0
    assert abs(sum(item.pagerank for item in metrics.nodes.values()) - 1.0) < 1e-6


def test_metrics_can_target_multiple_edge_kinds_explicitly() -> None:
    snapshot = GraphSnapshot(
        nodes=tuple(
            GraphNode(id=name, label=name, kind=NodeKind.PACKAGE) for name in ("pkg:A", "pkg:B")
        ),
        edges=(
            GraphEdge(
                id="e1", source="pkg:A", target="pkg:B", kind=EdgeKind.DEPENDS_ON, weight=2.0
            ),
            GraphEdge(
                id="e2", source="pkg:B", target="pkg:A", kind=EdgeKind.CO_CHANGES_WITH, weight=5.0
            ),
        ),
    )
    depends_only = GraphAnalytics.compute_metrics(snapshot, (EdgeKind.DEPENDS_ON,))
    assert depends_only.total_edges == 1
    assert depends_only.cycles == ()
    assert depends_only.nodes["pkg:A"].fan_out == 1

    both = GraphAnalytics.compute_metrics(snapshot, (EdgeKind.DEPENDS_ON, EdgeKind.CO_CHANGES_WITH))
    assert both.total_edges == 2
    assert len(both.cycles) == 1
    assert both.cycles[0].nodes == ("pkg:A", "pkg:B")


def test_empty_graph_metrics() -> None:
    metrics = GraphAnalytics.compute_metrics(GraphSnapshot())
    assert metrics.nodes == {}
    assert metrics.total_edges == 0
    assert metrics.max_instability is None
