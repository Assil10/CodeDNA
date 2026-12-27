"""Tests for deterministic graph serialization and Cytoscape export."""

from __future__ import annotations

import json

from app.modules.graph.builder import ArchitectureGraphBuilder
from app.modules.graph.serialization import edge_kinds_in, to_cytoscape, to_json, to_json_dict
from app.modules.static_analysis.models import (
    AnalysisResult,
    ComplexityMetrics,
    ImportRecord,
    Language,
    ParsedFile,
)


def sample() -> AnalysisResult:
    return AnalysisResult(
        files=(
            ParsedFile(
                path="pkg/a.py",
                module="pkg.a",
                language=Language.PYTHON,
                imports=(ImportRecord(from_module="pkg.b", raw_specifier="pkg.b"),),
                metrics=ComplexityMetrics(loc=4, sloc=3, cyclomatic=2),
            ),
            ParsedFile(
                path="pkg/b.py",
                module="pkg.b",
                language=Language.PYTHON,
                metrics=ComplexityMetrics(loc=2, sloc=2),
            ),
        )
    )


def test_cytoscape_preserves_kinds_and_relations() -> None:
    snapshot = ArchitectureGraphBuilder().build_file_graph(sample(), commit_sha="deadbeef")
    payload = to_cytoscape(snapshot)
    elements = payload["elements"]
    assert isinstance(elements, list)
    nodes = [item for item in elements if item["group"] == "nodes"]
    edges = [item for item in elements if item["group"] == "edges"]
    assert len(nodes) == 3  # two files + one package
    assert len(edges) == 3  # two contains + one imports
    edge_kinds = {item["data"]["kind"] for item in edges}
    assert edge_kinds == {"contains", "imports"}
    assert all("relation" in item["data"] for item in edges)
    assert payload["metadata"]["commit_sha"] == "deadbeef"
    assert set(payload["metadata"]["edge_kinds"]) == {"contains", "imports"}


def test_json_round_trip_and_determinism() -> None:
    from app.modules.graph.models import GraphSnapshot

    snapshot = ArchitectureGraphBuilder().build_file_graph(sample())
    encoded = to_json(snapshot)
    assert encoded == to_json(snapshot)
    restored = GraphSnapshot.model_validate_json(encoded)
    assert restored == snapshot
    assert to_json_dict(snapshot)["aggregation"] == "file"
    assert edge_kinds_in(snapshot) == ("contains", "imports")
    assert json.loads(encoded)["nodes"]
