# Architectural Graph (Module C)

## Problem it solves

An architecture is not a bag of files: the *kinds* of relationships between components matter.
Import dependencies, directory containment, call edges, derived package dependencies, and historical
co-change couplings answer different questions. Merging them into one unlabeled edge list produces
misleading cycles, distorted coupling metrics, and false risk signals. CodeDNA builds a typed,
directed graph with explicit edge semantics and a derived package-level projection.

## How it works internally

```
AnalysisResult (ParsedFile IR)
        │
        ▼
ArchitectureGraphBuilder.build_file_graph()
   ├── file nodes (path, module, package, language, complexity)
   ├── package nodes + CONTAINS edges (package → file)
   └── IMPORTS edges (file → file, resolved by canonical module key)
        │
        ▼
ArchitectureGraphBuilder.aggregate_packages()
   └── DEPENDS_ON edges (package → package, weighted by file import count)
        │
        ▼
GraphAnalytics.compute_metrics() / detect_cycles()
   └── edge-kind-scoped subgraph → fan-in/out, instability, betweenness, PageRank, SCC cycles
        │
        ▼
to_cytoscape() / to_json() — deterministic serialization
```

`GraphService.build(analysis, commit_sha)` returns both `file_graph` and `package_graph` with
metrics attached. Each `GraphSnapshot` records `aggregation`, `analysis_edge_kind`,
`file_to_package` mapping, warnings, and the edge-kind subset used for metrics — findings never
have to guess which semantics produced a number.

## Algorithms and decisions

1. **Relationship typing.** `EdgeKind` covers `imports`, `contains`, `calls`, `depends_on`, and
   `co_changes_with`. Each edge also carries `RelationConfidence` (`confirmed` or `inferred`) and
   evidence (raw import specifier or aggregation description). `calls` and `co_changes_with` are
   reserved for future modules; static analysis does not fabricate them.
2. **Module resolution.** An `ImportRecord.from_module` is matched against the set of parsed
   modules by exact key first, then longest module prefix (so `pkg.services.run` resolves to
   `pkg/services.py` if that file exists, else `pkg/services/run.py`). Unresolved specifiers —
   standard library, third-party packages, or symbols inside modules — are counted in warnings,
   never invented as graph nodes.
3. **Explicit package projection.** `package_of(path)` derives the package from the directory
   path (`pkg/sub/a.py` → `pkg.sub`, root files → `<root>`) and is stored as `file_to_package` on
   both snapshots. Cross-package `imports` edges are aggregated into `depends_on` edges with
   `weight` equal to the number of underlying file import edges; intra-package imports become
   internal coupling rather than self-edges. If any underlying edge is `inferred`, the aggregated
   edge is marked `inferred`.
4. **Edge-scoped metrics.** `GraphAnalytics.subgraph(snapshot, edge_kinds)` filters to an explicit
   tuple of kinds before computing anything. Fan-in/fan-out count distinct edges; coupling is their
   sum; instability is `fan_out / (fan_in + fan_out)` (0 for isolated nodes), following Robert
   Martin's instability metric. Betweenness centrality (shortest-path mediation) and PageRank
   (weighted by edge weight) use NetworkX on the same subgraph.
5. **Cycle detection.** Strongly connected components of size ≥ 2 (plus self-loops) are reported
   as `Cycle` records tagged with the `edge_kinds` subset that produced them. Components are sorted
   deterministically by descending size and node IDs.

## How to test it

```powershell
Push-Location backend
.\.venv\Scripts\python -m pytest -q tests/test_graph_builder.py tests/test_graph_metrics.py tests/test_graph_serialization.py tests/test_graph_service.py
Pop-Location
```

Tests verify edge-kind separation, external-import warnings, inferred-relation propagation,
aggregated weights, explicit file→package mapping, instability arithmetic, cycle detection scoped
to one edge kind, Cytoscape/JSON export, and end-to-end multi-language graph construction.

## What to understand before an interview

- **Why typed edges?** A cycle of `imports` means potential initialization/runtime coupling; a
  cycle of `contains` is impossible by construction; a `co_changes_with` cycle is a historical
  Signal, not a compile-time dependency. Mixing them invalidates every downstream metric.
- **Why a derived package projection instead of a second parser?** Package dependencies should be
  a lossless aggregation of file dependencies with an auditable mapping, not a separate heuristic
  that can disagree with the file graph. The explicit `file_to_package` map makes the projection
  reproducible.
- **Why instability?** Instability measures how much a component depends on others relative to how
  much others depend on it (`0` = maximally stable/foundation, `1` = maximally unstable/volatile).
  In M4/M5 it is combined with churn to identify components that are both heavily depended upon and
  frequently changing.
- **Why strongly connected components for cycles?** Tarjan SCC finds all cyclic groups in linear
  time and is deterministic after sorting, unlike enumerating every elementary cycle, which can
  explode exponentially in dense graphs.
- **Trade-off:** instability uses unweighted edge counts so it matches classic definitions; for
  weighted importance, `depends_on.edge.weight` and PageRank are available separately.
