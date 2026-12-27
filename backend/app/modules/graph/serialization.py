"""Deterministic serialization formats for graph storage and frontend rendering."""

from __future__ import annotations

import json

from app.modules.graph.models import EdgeKind, GraphSnapshot


def to_json_dict(snapshot: GraphSnapshot) -> dict[str, object]:
    """Return a JSON-compatible dictionary of the full typed snapshot."""
    return snapshot.model_dump(mode="json")


def to_json(snapshot: GraphSnapshot) -> str:
    """Serialize a snapshot deterministically for artifact storage."""
    return json.dumps(to_json_dict(snapshot), indent=2, sort_keys=True)


def to_cytoscape(snapshot: GraphSnapshot) -> dict[str, object]:
    """Produce Cytoscape.js elements with explicit edge kinds and relation confidence."""
    elements: list[dict[str, object]] = []
    for node in snapshot.nodes:
        elements.append(
            {
                "group": "nodes",
                "data": {
                    "id": node.id,
                    "label": node.label,
                    "kind": node.kind.value,
                    "module": node.module,
                    "package": node.package,
                    "language": node.language,
                    "symbol_count": node.symbol_count,
                    "cyclomatic": node.complexity.cyclomatic if node.complexity else None,
                },
            }
        )
    for edge in snapshot.edges:
        elements.append(
            {
                "group": "edges",
                "data": {
                    "id": edge.id,
                    "source": edge.source,
                    "target": edge.target,
                    "kind": edge.kind.value,
                    "relation": edge.relation.value,
                    "weight": edge.weight,
                    "evidence": edge.evidence,
                },
            }
        )
    present_kinds = tuple(sorted({edge.kind.value for edge in snapshot.edges}))
    return {
        "elements": elements,
        "metadata": {
            "commit_sha": snapshot.commit_sha,
            "aggregation": snapshot.aggregation,
            "analysis_edge_kind": snapshot.analysis_edge_kind.value,
            "edge_kinds": list(present_kinds),
            "node_count": len(snapshot.nodes),
            "edge_count": len(snapshot.edges),
            "warnings": list(snapshot.warnings),
        },
    }


def edge_kinds_in(snapshot: GraphSnapshot) -> tuple[EdgeKind, ...]:
    """Return sorted distinct edge kinds present in a snapshot."""
    return tuple(sorted({edge.kind for edge in snapshot.edges}, key=lambda kind: kind.value))
