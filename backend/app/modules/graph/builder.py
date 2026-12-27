"""Build typed architectural graphs from the static-analysis IR."""

from __future__ import annotations

from collections import defaultdict
from pathlib import PurePosixPath

from app.modules.graph.models import (
    EdgeKind,
    GraphEdge,
    GraphNode,
    GraphSnapshot,
    NodeKind,
)
from app.modules.static_analysis.models import AnalysisResult, RelationConfidence

ROOT_PACKAGE = "<root>"


def package_of(path: str) -> str:
    """Derive a canonical package name from a repository-relative file path."""
    parent = PurePosixPath(path.replace("\\", "/")).parent
    parts = [part for part in parent.parts if part not in ("", ".")]
    return ".".join(parts) if parts else ROOT_PACKAGE


def _package_node_id(package: str) -> str:
    return f"pkg:{package}"


class ArchitectureGraphBuilder:
    """Create file-level graphs and their explicit package-level projection."""

    def build_file_graph(
        self,
        analysis: AnalysisResult,
        *,
        commit_sha: str | None = None,
    ) -> GraphSnapshot:
        """Build a file-level graph with `contains` and `imports` edges."""
        nodes: list[GraphNode] = []
        edges: list[GraphEdge] = []
        warnings = list(analysis.warnings)
        file_to_package: dict[str, str] = {}
        modules: dict[str, str] = {}
        packages: set[str] = set()

        for parsed in analysis.files:
            path = parsed.path
            package = package_of(path)
            file_to_package[path] = package
            packages.add(package)
            modules[parsed.module] = path
            nodes.append(
                GraphNode(
                    id=path,
                    label=PurePosixPath(path).name,
                    kind=NodeKind.FILE,
                    module=parsed.module,
                    package=package,
                    language=str(parsed.language),
                    complexity=parsed.metrics,
                    symbol_count=len(parsed.symbols),
                )
            )

        for package in sorted(packages):
            nodes.append(
                GraphNode(
                    id=_package_node_id(package),
                    label=package,
                    kind=NodeKind.PACKAGE,
                    package=package,
                )
            )
            for path in sorted(p for p, pkg in file_to_package.items() if pkg == package):
                edges.append(
                    GraphEdge(
                        id=f"contains:{_package_node_id(package)}->{path}",
                        source=_package_node_id(package),
                        target=path,
                        kind=EdgeKind.CONTAINS,
                        relation=RelationConfidence.CONFIRMED,
                        evidence="directory containment",
                    )
                )

        seen: set[tuple[str, str, RelationConfidence]] = set()
        unresolved = 0
        for parsed in analysis.files:
            for record in parsed.imports:
                target = self._resolve_module(record.from_module, modules)
                if target is None or target == parsed.path:
                    if target is None:
                        unresolved += 1
                    continue
                key = (parsed.path, target, record.relation)
                if key in seen:
                    continue
                seen.add(key)
                edges.append(
                    GraphEdge(
                        id=f"imports:{parsed.path}->{target}:{record.relation.value}",
                        source=parsed.path,
                        target=target,
                        kind=EdgeKind.IMPORTS,
                        relation=record.relation,
                        evidence=record.raw_specifier,
                    )
                )

        if unresolved:
            warnings.append(
                f"{unresolved} import specifier(s) could not be matched to an analyzed file "
                "(external dependencies and unresolved symbols are not graph nodes)."
            )

        nodes.sort(key=lambda node: (node.kind.value, node.id))
        edges.sort(key=lambda edge: (edge.kind.value, edge.id))
        return GraphSnapshot(
            commit_sha=commit_sha,
            aggregation="file",
            analysis_edge_kind=EdgeKind.IMPORTS,
            nodes=tuple(nodes),
            edges=tuple(edges),
            file_to_package=file_to_package,
            warnings=tuple(warnings),
        )

    @staticmethod
    def _resolve_module(specifier: str, modules: dict[str, str]) -> str | None:
        """Resolve an import target against analyzed modules via exact or longest-prefix match."""
        if specifier in modules:
            return modules[specifier]
        candidates = [
            (len(module), path)
            for module, path in modules.items()
            if specifier.startswith(f"{module}.")
        ]
        if candidates:
            return max(candidates, key=lambda item: item[0])[1]
        return None

    def aggregate_packages(self, file_graph: GraphSnapshot) -> GraphSnapshot:
        """Project file-level `imports` edges into weighted package-level `depends_on` edges."""
        if file_graph.aggregation != "file":
            raise ValueError("Package aggregation requires a file-level graph")

        mapping = file_graph.file_to_package
        packages: set[str] = set(mapping.values())
        for node in file_graph.nodes:
            if node.kind == NodeKind.PACKAGE and node.package:
                packages.add(node.package)

        nodes = tuple(
            GraphNode(
                id=_package_node_id(package),
                label=package,
                kind=NodeKind.PACKAGE,
                package=package,
                symbol_count=sum(
                    node.symbol_count
                    for node in file_graph.nodes
                    if node.kind == NodeKind.FILE and mapping.get(node.id) == package
                ),
            )
            for package in sorted(packages)
        )

        grouped: dict[tuple[str, str], list[GraphEdge]] = defaultdict(list)
        for edge in file_graph.edges:
            if edge.kind != EdgeKind.IMPORTS:
                continue
            src = mapping.get(edge.source)
            dst = mapping.get(edge.target)
            if src is None or dst is None or src == dst:
                continue
            grouped[(src, dst)].append(edge)

        edges: list[GraphEdge] = []
        for (src, dst), underlying in sorted(grouped.items()):
            relation = (
                RelationConfidence.INFERRED
                if any(item.relation == RelationConfidence.INFERRED for item in underlying)
                else RelationConfidence.CONFIRMED
            )
            edges.append(
                GraphEdge(
                    id=f"depends_on:{_package_node_id(src)}->{_package_node_id(dst)}",
                    source=_package_node_id(src),
                    target=_package_node_id(dst),
                    kind=EdgeKind.DEPENDS_ON,
                    relation=relation,
                    weight=float(len(underlying)),
                    evidence=f"aggregated from {len(underlying)} file import edge(s)",
                )
            )

        warnings = [
            *file_graph.warnings,
            "Package graph is a derived projection: contains edges are omitted and "
            "imports are aggregated into weighted depends_on edges.",
        ]
        return GraphSnapshot(
            commit_sha=file_graph.commit_sha,
            aggregation="package",
            analysis_edge_kind=EdgeKind.DEPENDS_ON,
            nodes=nodes,
            edges=tuple(edges),
            file_to_package=dict(mapping),
            warnings=tuple(warnings),
        )
