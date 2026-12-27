"""End-to-end tests of static analysis -> file graph -> package graph."""

from __future__ import annotations

from app.modules.graph.metrics import GraphAnalytics
from app.modules.graph.models import EdgeKind, NodeKind
from app.modules.graph.service import GraphService
from app.modules.static_analysis.analyzer import StaticAnalysisService

SOURCES = {
    "pkg/api.py": "from . import service\nimport json\n\ndef handle():\n    return service.run()\n",
    "pkg/service.py": "from ..web.client import fetch\n\ndef run():\n    return fetch()\n",
    "web/client.py": "from pkg.api import handle\n\ndef fetch():\n    return handle()\n",
    "README.md": "# not source",
}


def test_graph_service_builds_both_projections_with_metrics() -> None:
    analysis = StaticAnalysisService().analyze_sources(SOURCES)
    result = GraphService().build(analysis, commit_sha="sha-1")

    file_graph = result.file_graph
    package_graph = result.package_graph
    assert file_graph.commit_sha == "sha-1"
    assert {node.id for node in file_graph.nodes if node.kind == NodeKind.FILE} == set(SOURCES) - {
        "README.md"
    }
    assert file_graph.metrics is not None
    assert file_graph.metrics.edge_kinds == (EdgeKind.IMPORTS,)
    assert len(file_graph.metrics.cycles) == 1
    assert file_graph.metrics.cycles[0].nodes == (
        "pkg/api.py",
        "pkg/service.py",
        "web/client.py",
    )
    assert "README.md" not in file_graph.file_to_package

    assert package_graph.metrics is not None
    assert package_graph.metrics.edge_kinds == (EdgeKind.DEPENDS_ON,)
    assert len(package_graph.metrics.cycles) == 1
    assert package_graph.metrics.cycles[0].nodes == ("pkg:pkg", "pkg:web")
    assert (
        GraphAnalytics.detect_cycles(package_graph, (EdgeKind.DEPENDS_ON,))
        == package_graph.metrics.cycles
    )
    assert GraphAnalytics.detect_cycles(package_graph, (EdgeKind.CO_CHANGES_WITH,)) == ()
