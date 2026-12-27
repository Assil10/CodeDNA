"""Typed graph entities and derived projection metadata."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.static_analysis.models import ComplexityMetrics, RelationConfidence


class NodeKind(StrEnum):
    FILE = "file"
    PACKAGE = "package"
    SYMBOL = "symbol"


class EdgeKind(StrEnum):
    """Edge semantics are mutually exclusive and must never be merged."""

    IMPORTS = "imports"
    CONTAINS = "contains"
    CALLS = "calls"
    DEPENDS_ON = "depends_on"
    CO_CHANGES_WITH = "co_changes_with"


class GraphNode(BaseModel):
    id: str
    label: str
    kind: NodeKind
    module: str | None = None
    package: str | None = None
    language: str | None = None
    complexity: ComplexityMetrics | None = None
    symbol_count: int = 0


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    kind: EdgeKind
    relation: RelationConfidence = RelationConfidence.CONFIRMED
    weight: float = Field(default=1.0, gt=0)
    evidence: str | None = None


class Cycle(BaseModel):
    edge_kinds: tuple[EdgeKind, ...]
    nodes: tuple[str, ...]
    size: int = Field(ge=1)


class NodeMetrics(BaseModel):
    node_id: str
    edge_kinds: tuple[EdgeKind, ...]
    fan_in: int = Field(ge=0)
    fan_out: int = Field(ge=0)
    coupling: int = Field(ge=0)
    instability: float = Field(ge=0, le=1)
    betweenness_centrality: float = Field(ge=0, le=1)
    pagerank: float = Field(ge=0, le=1)


class GraphMetrics(BaseModel):
    edge_kinds: tuple[EdgeKind, ...]
    nodes: dict[str, NodeMetrics] = Field(default_factory=dict)
    cycles: tuple[Cycle, ...] = ()
    total_edges: int = Field(ge=0)
    max_instability: float | None = None


class GraphSnapshot(BaseModel):
    """A single commit's graph, tagged with its aggregation level and edge semantics."""

    commit_sha: str | None = None
    aggregation: Literal["file", "package"] = "file"
    analysis_edge_kind: EdgeKind = EdgeKind.IMPORTS
    nodes: tuple[GraphNode, ...] = ()
    edges: tuple[GraphEdge, ...] = ()
    file_to_package: dict[str, str] = Field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    metrics: GraphMetrics | None = None
