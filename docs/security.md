# Security Model

Analyzed repositories are **untrusted input**. CodeDNA never executes analyzed code, scripts,
hooks, or build commands; it reads Git objects and source text through hardened, confined paths.

## Controls

### Source validation (`app/modules/git_intel/security.py`)

- Remote clones accept only `https://` or `git@host:path` URLs with hosts in
  `CODENA_ALLOWED_CLONE_HOSTS`. Embedded credentials, option injection (`-` prefixes),
  control characters, and `file://` URLs are rejected → `RepositoryValidationError` → HTTP `400`.
- Local paths are resolved (including symlinks) and must stay inside `CODENA_CLONE_ROOT`.
- Tree-relative paths reject absolute paths, backslashes, NUL bytes, and `..`/`.` segments.
- Git subprocesses run with `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=os.devnull`,
  `GIT_TERMINAL_PROMPT=0`, `GIT_LFS_SKIP_SMUDGE=1`, and `GIT_OPTIONAL_LOCKS=0`, ignoring user
  config, hooks, prompts, and smudge filters. Remote clones use `--no-checkout`.

### Resource limits (`app/core/config.py`)

`CODENA_MAX_REPO_SIZE_MB`, `CODENA_MAX_COMMITS_PER_ANALYSIS`, `CODENA_MAX_FILES_PER_SNAPSHOT`,
and `CODENA_CLONE_TIMEOUT_SECONDS` bound work performed on a single repository. Static analysis
also caps individual file size and skips binary/unreadable blobs with warnings.

### Artifact confinement (`app/services/artifact_store.py`)

- Run IDs and artifact kinds must match `^[A-Za-z0-9_-]{1,64}$`.
- Every read/write target is resolved and verified to stay under `CODENA_ARTIFACT_ROOT`.
- SHA-256 checksums are recorded in PostgreSQL and verified on every artifact read; a mismatch
  returns HTTP `409`.

### API boundary (`app/api/schemas.py`, `app/core/redaction.py`, `app/api/deps.py`)

- `RepositoryRead` never exposes `source_value` (local absolute paths stay server-side).
- `redact_secrets()` strips private-key blocks, cloud/provider tokens, credential URLs, bearer
  tokens, and common `password=`/`api_key=` assignments from commit messages, evidence details,
  explanations, errors, and warnings before they are stored or returned.
- Static analysis parses source text into ASTs; it never imports, evaluates, or executes it.
- When `CODENA_AUTH_ENABLED=true`, all analysis endpoints require
  `Authorization: Bearer <CODENA_SECRET_KEY>` compared with `hmac.compare_digest`. Health
  endpoints remain public for orchestration probes. Production (`CODENA_ENVIRONMENT=prod`)
  fails fast if `CODENA_SECRET_KEY` is missing.
- `/api/v1/health/config` returns only non-sensitive capabilities and limits.

## Known boundaries

- Commit timestamps and author emails come from repository metadata and are not verified
  identities; risk findings treat email only as a coarse contributor proxy.
- Redaction covers common credential formats, not arbitrary sensitive business data. Private
  repositories should remain private and be analyzed in an isolated deployment.
- Repository analysis must run as an unprivileged user (the Dockerfile uses UID 10001) with
  read-only access to anything outside its assigned clone/artifact directories.
