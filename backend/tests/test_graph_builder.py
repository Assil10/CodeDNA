"""Unit tests for typed graph construction and package projection."""

from __future__ import annotations

from app.modules.graph.builder import ArchitectureGraphBuilder, package_of
from app.modules.graph.models import EdgeKind, NodeKind
from app.modules.static_analysis.models import (
    AnalysisResult,
    ComplexityMetrics,
    ImportRecord,
    Language,
    ParsedFile,
    RelationConfidence,
)


def parsed(path: str, imports: list[ImportRecord]) -> ParsedFile:
    return ParsedFile(
        path=path,
        module=path.removesuffix(".py").replace("/", "."),
        language=Language.PYTHON,
        imports=tuple(imports),
        metrics=ComplexityMetrics(loc=10, sloc=8),
    )


def import_spec(
    from_module: str, relation: RelationConfidence = RelationConfidence.CONFIRMED
) -> ImportRecord:
    return ImportRecord(from_module=from_module, raw_specifier=from_module, relation=relation)


def sample_analysis() -> AnalysisResult:
    return AnalysisResult(
        files=(
            parsed("pkg/api.py", [import_spec("pkg.service.Service"), import_spec("requests.get")]),
            parsed(
                "pkg/service.py",
                [
                    import_spec("pkg.util"),
                    import_spec("web.client.fetch", RelationConfidence.INFERRED),
                ],
            ),
            parsed("pkg/util.py", []),
            parsed("web/client.py", [import_spec("pkg.api")]),
        )
    )


def test_package_of_paths() -> None:
    assert package_of("pkg/sub/a.py") == "pkg.sub"
    assert package_of("main.py") == "<root>"


def test_file_graph_nodes_imports_and_contains() -> None:
    snapshot = ArchitectureGraphBuilder().build_file_graph(sample_analysis(), commit_sha="abc123")
    assert snapshot.commit_sha == "abc123"
    assert snapshot.aggregation == "file"
    assert snapshot.analysis_edge_kind == EdgeKind.IMPORTS

    file_nodes = {node.id for node in snapshot.nodes if node.kind == NodeKind.FILE}
    package_nodes = {node.id for node in snapshot.nodes if node.kind == NodeKind.PACKAGE}
    assert file_nodes == {"pkg/api.py", "pkg/service.py", "pkg/util.py", "web/client.py"}
    assert package_nodes == {"pkg:pkg", "pkg:web"}
    assert snapshot.file_to_package["pkg/api.py"] == "pkg"

    imports = [edge for edge in snapshot.edges if edge.kind == EdgeKind.IMPORTS]
    contains = [edge for edge in snapshot.edges if edge.kind == EdgeKind.CONTAINS]
    assert len(contains) == 4
    assert {edge.source for edge in contains} == package_nodes
    targets = {(edge.source, edge.target, edge.relation) for edge in imports}
    assert ("pkg/api.py", "pkg/service.py", RelationConfidence.CONFIRMED) in targets
    assert ("pkg/service.py", "pkg/util.py", RelationConfidence.CONFIRMED) in targets
    assert ("pkg/service.py", "web/client.py", RelationConfidence.INFERRED) in targets
    assert ("web/client.py", "pkg/api.py", RelationConfidence.CONFIRMED) in targets
    assert all("requests" not in edge.target for edge in imports)
    assert any("1 import specifier" in warning for warning in snapshot.warnings)


def test_package_projection_aggregates_imports_into_depends_on() -> None:
    builder = ArchitectureGraphBuilder()
    file_graph = builder.build_file_graph(sample_analysis())
    package_graph = builder.aggregate_packages(file_graph)

    assert package_graph.aggregation == "package"
    assert package_graph.analysis_edge_kind == EdgeKind.DEPENDS_ON
    assert {node.id for node in package_graph.nodes} == {"pkg:pkg", "pkg:web"}
    assert not any(
        edge.kind in (EdgeKind.CONTAINS, EdgeKind.IMPORTS) for edge in package_graph.edges
    )
    depends = {(edge.source, edge.target): edge for edge in package_graph.edges}
    assert set(depends) == {("pkg:pkg", "pkg:web"), ("pkg:web", "pkg:pkg")}
    assert depends[("pkg:pkg", "pkg:web")].weight == 1.0
    assert depends[("pkg:pkg", "pkg:web")].relation == RelationConfidence.INFERRED
    assert depends[("pkg:web", "pkg:pkg")].weight == 1.0
    assert depends[("pkg:web", "pkg:pkg")].relation == RelationConfidence.CONFIRMED
    assert package_graph.file_to_package == file_graph.file_to_package
    assert any("derived projection" in warning for warning in package_graph.warnings)


def test_multiple_file_imports_aggregate_weight() -> None:
    analysis = AnalysisResult(
        files=(
            parsed("a/one.py", [import_spec("b.x"), import_spec("b.y")]),
            parsed("a/two.py", [import_spec("b.x")]),
            parsed("b/x.py", []),
            parsed("b/y.py", []),
        )
    )
    builder = ArchitectureGraphBuilder()
    package_graph = builder.aggregate_packages(builder.build_file_graph(analysis))
    depends = [edge for edge in package_graph.edges if edge.kind == EdgeKind.DEPENDS_ON]
    assert len(depends) == 1
    assert depends[0].weight == 3.0
    assert depends[0].evidence == "aggregated from 3 file import edge(s)"


def test_projecting_package_graph_twice_is_rejected() -> None:
    builder = ArchitectureGraphBuilder()
    package_graph = builder.aggregate_packages(builder.build_file_graph(sample_analysis()))
    try:
        builder.aggregate_packages(package_graph)
    except ValueError as exc:
        assert "file-level" in str(exc)
    else:
        raise AssertionError("Expected ValueError")
