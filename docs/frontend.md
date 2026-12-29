# Frontend Implementation (M8)

## Problems it solves

M7 exposed every analysis result through a typed REST API, but the product still had only the M0
status shell. M8 turns that API into seven evidence-first views with real data: no hardcoded
charts, no fabricated scores, no placeholder graphs. It also keeps the honest separation between
deterministic risk findings and experimental ML predictions visible in the interface.

## Internals

```text
App (per-instance QueryClientProvider)
  ├── BackendState: Promise.all([fetchHealth, fetchConfigSummary]) with AbortController
  ├── hash routing: #/overview | #/explorer | #/graph | #/timeline | #/risk | #/predictions | #/reports
  ├── active run selection (auto-prefers latest succeeded run; user selection pins the choice)
  ├── AuthControl (memory-only bearer token when auth_enabled)
  └── 7 pages ◄── hooks/useRunData.ts (React Query, retry: false, 10s staleTime)
                        │
                        ▼
             lib/api.ts (typed DTOs matching backend/app/api/schemas.py)
                        │  /api/v1 through Vite dev proxy → localhost:8000
                        ▼
       FastAPI + ArtifactStore (Cytoscape/typed graphs, JSON/PDF reports)
```

### Typed API client (`src/lib/api.ts`)

- Mirrors the backend Pydantic DTOs: `RunSummary`, `RunDetail`, `FileMetric`, `CoChange`, `Finding`,
  `GroundedExplanation`, `MLExperiment`, `ExperimentRead`, `Commit`, `CytoscapeGraph`, `TypedGraph`,
  `Artifact`, `HealthStatus`, `ConfigSummary`.
- `request<T>()` centralizes `AbortSignal`, JSON parsing, in-memory bearer token injection, and
  descriptive API errors (surfacing redacted backend `detail` text with `HTTP <status>` fallback).
- `getGraph<T>(runId, level, format, signal)` requests the `cytoscape` or `typed` projection from
  checksummed artifacts; `getReportPdf()` resolves the `Content-Disposition` filename and returns
  bytes as a `Blob`.
- `setAuthToken()` / `getAuthToken()` keep the token in a module-level variable — never in
  `localStorage`, `sessionStorage`, or URLs.

### Data hooks (`src/hooks/useRunData.ts`)

React Query keys are namespaced by resource and run id (`['graph', runId, level, format]`).
Queries disable themselves when no run is selected and pass `AbortSignal` to the client. Active
`queued`/`running` runs poll every 2 seconds until terminal status, so async Celery executions
appear without manual refresh. `retry: false` prevents noisy repeated failures on 4xx responses.

### Pages and shared components

| Page | Data rendered |
| --- | --- |
| `OverviewPage` | Exact M0 status card strings (health, version, languages), run/repository lists, summary metrics, evidence window, warnings, analysis submission and rerun |
| `ExplorerPage` | Rename-aware file metrics with alias display, sorting and path/alias filtering, co-change coupling table, expandable first-parent commit changes |
| `GraphPage` | Cytoscape.js canvas with edge-kind colors/dashes, file/package toggle, edge semantics legend, edge-scoped cycles/coupling/instability/PageRank, typed graph warnings |
| `TimelinePage` | Recharts insertions/deletions bar chart, cumulative churn area chart in chronological order, contributor distribution, commit sequence table |
| `RiskPage` | Deterministic findings with severity/category filters, formula version and formula, metrics, commit evidence, assumptions/limitations, confidence, and grounded explanation |
| `PredictionsPage` | Explicit `insufficient_data` state with zero predictions; when evaluated: expanding-window folds, validation/held-out/baseline PR-AUC, calibration bins, candidate models, per-prediction log-odds/ablation attributions |
| `ReportsPage` | Checksummed artifact list, stored grounded report summary, JSON view, and PDF download via `URL.createObjectURL` with `revokeObjectURL` cleanup |

`GroundedExplanationView` renders the backend explanation DTO verbatim (summary, formula,
assumptions, evidence lines, suggested investigation, confidence note, limitations, grounded-in
feature names) instead of re-deriving prose in the browser. `Ui.tsx` centralizes cards, loading,
empty, error, notice, and warning-list states.

### Routing, auth, and bundling

- Hash routing is used so a static frontend container can be served without rewriting history API
  paths; `hashchange` is subscribed once in `AppBody`.
- `AuthControl` appears only when `/api/v1/config` reports `auth_enabled`; the token is never
  persisted to browser storage. Health endpoints remain public.
- `vite.config.ts` splits `react`, `charts`, `graph`, and `viz-core` chunks so the initial bundle
  stays small and the production build has no chunk-size warnings.

## Why these decisions

1. **React Query for server state.** Analyses are asynchronous, cacheable, and shared across pages.
   Query keys invalidate cleanly after starting or rerunning an analysis, and request cancellation
   on unmount prevents stale responses from overwriting newer data.
2. **DTO parity with Pydantic schemas.** A single typed client makes contract drift a compile-time
   error instead of a runtime surprise; tests assert exact request URLs and payload shapes.
3. **Hash routing instead of BrowserRouter.** Docker/W nginx or static hosting needs no special
   fallback rule for deep links like `#/risk`, and there is no server-side dependency.
4. **Memory-only bearer token.** Avoiding `localStorage` reduces exposure to XSS token theft; the
   cost is re-entering the token after a reload, which is acceptable for an internal/CLI-backed tool.
5. **No browser-side derivation of risk or predictions.** Every number shown comes from stored API
   payloads. Re-computing metrics in the UI would risk divergence from the audited backend results.
6. **Explicit insufficient-data view.** PredictionsPage renders a dedicated explanation when no
   validated model exists rather than quietly showing empty tables that could be misread as zero risk.

## Testing

```powershell
Push-Location frontend
npm run lint
npm run typecheck
npm test
npm run build
Pop-Location
```

`src/__tests__/api.test.ts` covers health parsing, error formatting, redacted backend errors,
bearer header/JSON payload, parameterized graph/commit URLs, and PDF filename extraction.
`src/__tests__/pages.test.tsx` uses `src/__tests__/fixtures.ts` to exercise all seven pages,
navigation, analysis submission, expandable commit diffs, graph level switching, grounded finding
details, honest insufficient-data reporting, evaluated calibration/attributions, and PDF download.
`cytoscape` and `recharts` are stubbed in jsdom because they require a real canvas/DOM layout.

## What to understand before an interview

- **Why `retry: false`?** Most failures here are deterministic (bad URL, auth error, missing run,
  invalid artifact). Retrying only adds latency and noise; polling is reserved for active runs.
- **Why separate `cytoscape` and `typed` graph queries?** Cytoscape elements are a rendering
  projection (labels, colors, dash styles), while the typed graph carries auditable metrics and
  warnings. Keeping them separate prevents visualization concerns from corrupting analysis data.
- **Why canonical run ids in query keys?** Switching the selected run must never show metrics from
  a previous repository under the new run's header.
- **Why `AbortController` on every request?** Users navigate quickly between pages; cancellation
  avoids out-of-order responses and React state updates after unmount.
- **Why `URL.revokeObjectURL` after download?** Blob URLs retain the PDF bytes in memory until
  explicitly released; failing to revoke leaks memory during repeated report downloads.
- **Why `manualChunks`?** Cytoscape and Recharts pull in large dependency trees; splitting them
  makes caching and initial load more predictable without changing runtime behavior.
