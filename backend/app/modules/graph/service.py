"""Orchestration of graph construction, projection, and metric computation."""

from __future__ import annotations

from pydantic import BaseModel

from app.modules.graph.builder import ArchitectureGraphBuilder
from app.modules.graph.metrics import GraphAnalytics
from app.modules.graph.models import GraphSnapshot
from app.modules.static_analysis.models import AnalysisResult


class GraphAnalysis(BaseModel):
    file_graph: GraphSnapshot
    package_graph: GraphSnapshot


class GraphService:
    """Turn parsed files into typed file-level and package-level graphs with metrics."""

    def __init__(self, builder: ArchitectureGraphBuilder | None = None) -> None:
        self._builder = builder or ArchitectureGraphBuilder()

    def build(
        self,
        analysis: AnalysisResult,
        *,
        commit_sha: str | None = None,
    ) -> GraphAnalysis:
        file_graph = self._builder.build_file_graph(analysis, commit_sha=commit_sha)
        package_graph = self._builder.aggregate_packages(file_graph)
        return GraphAnalysis(
            file_graph=file_graph.model_copy(
                update={"metrics": GraphAnalytics.compute_metrics(file_graph)}
            ),
            package_graph=package_graph.model_copy(
                update={"metrics": GraphAnalytics.compute_metrics(package_graph)}
            ),
        )
