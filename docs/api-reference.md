# API Reference (v1)

All endpoints are prefixed with `/api/v1`. Request and response bodies are JSON except
`GET /runs/{run_id}/report?format=pdf`, which returns `application/pdf` as an attachment.
Health endpoints are always public; all other endpoints require a bearer token equal to
`CODENA_SECRET_KEY` when `CODENA_AUTH_ENABLED=true`.

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Liveness and service version. |
| `GET` | `/health/config` | Non-sensitive capabilities, limits, and allowed clone hosts. |
| `GET` | `/repositories` | Registered repositories with latest run status. |
| `GET` | `/repositories/{repository_id}` | Single repository metadata (never server paths). |
| `POST` | `/analyses` | Validate and start an analysis (`201` sync, `202` queued). |
| `POST` | `/repositories/{repository_id}/analyses` | Re-run analysis on an existing repository. |
| `GET` | `/runs` | Recent runs (paginated by `limit`). |
| `GET` | `/runs/{run_id}` | Full run: summary, metrics, co-changes, findings, ML experiment, artifacts. |
| `GET` | `/runs/{run_id}/commits` | Commit history and first-parent file changes (`limit`, `offset`). |
| `GET` | `/runs/{run_id}/findings` | Deterministic risk findings; optional `category` / `severity` filters. |
| `GET` | `/runs/{run_id}/predictions` | ML experiment metrics, predictions, and grounded explanations. |
| `GET` | `/runs/{run_id}/graph` | Stored graph artifact (`level=file\|package`, `format=typed\|cytoscape`). |
| `GET` | `/runs/{run_id}/report` | Stored report (`format=json\|pdf`). |

### Starting an analysis

```json
POST /api/v1/analyses
{
  "source": { "kind": "remote", "value": "https://github.com/owner/repo.git" },
  "branch": "main"
}
```

`kind` is `remote` or `local`. Local paths must resolve inside `CODENA_CLONE_ROOT`;
remote hosts must appear in `CODENA_ALLOWED_CLONE_HOSTS`. Validation failures return `400`
with a redacted error message. A run pins `commit_sha` at submission time so the worker
analyzes the exact commit observed by the API.

### Response shape notes

- `GET /runs/{run_id}` includes `findings[]` with both raw metrics/evidence/formula and a
  `grounded_explanation` object derived solely from that stored evidence.
- `ml_experiment.experiment` includes the full backtest (`window`, `dataset`, `folds`,
  `validation_metrics`, `held_out_metrics`, `baseline_held_out_metrics`,
  `candidate_results`, `beats_baseline`) and `predictions`. When data is insufficient,
  `status = "insufficient_data"`, `insufficient_reason` is populated, and `predictions` is empty.
- `ml_experiment.prediction_explanations` maps file paths to grounded explanations.
- Artifact responses are verified against the SHA-256 checksums stored in `artifacts`;
  a mismatch returns `409`.

## Error codes

| Status | Meaning |
| --- | --- |
| `400` | Invalid or disallowed repository source, or invalid analysis request. |
| `401` | Missing or invalid bearer token when auth is enabled. |
| `404` | Unknown repository, run, or artifact. |
| `409` | Stored artifact failed integrity verification. |
