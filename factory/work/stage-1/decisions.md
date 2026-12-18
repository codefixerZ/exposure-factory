# Stage 1 decisions and interface contract

## Architecture

The stage-1 service is a Python 3.12 standard-library HTTP service in `stage-1/`. Three seats own disjoint files:

| Work item | Owner | Files owned |
|---|---|---|
| `1-core` | Builder A | `stage-1/core.py`, `stage-1/tests/unit/test_core.py` |
| `1-http` | Builder B | `stage-1/app.py`, `stage-1/http_api.py`, `stage-1/Dockerfile`, `stage-1/RUN.md`, `stage-1/tests/unit/test_http.py` |
| `1-planner` | Optimiser | `stage-1/planner.py`, `stage-1/tests/unit/test_planner.py` |

The Verifier owns `stage-1/tests/spec/` and `factory/work/stage-1/review.md`, `faults/`, `faults.json`, `coverage.md`.

## Module interface (binding)

### `core.py`

- `class ApiError(Exception)` with attributes `status: int`, `code: str`, `message: str`.
- Validation helpers: `validate_id(value)`, `validate_package(value)`, `validate_version(value)`, `validate_day(value)`, `validate_criticality(value)`, `validate_windows(value)`, `validate_ranges(value)`; each raises `ApiError(422, "validation_failed")` on invalid input and returns the normalized value. Version comparison is numeric tuple `(major, minor, patch)`.
- Body validators, each taking the parsed JSON object and raising `ApiError(422, "validation_failed")` for malformed/missing/wrong-type/unknown fields or out-of-range values, returning normalized data:
  - `validate_reset_body(body)`
  - `validate_release_body(body)`
  - `validate_advisory_body(body)`
  - `validate_exploited_body(body)`
  - `validate_scan_body(body)`
  - `validate_change_body(body)`
  - `validate_token_body(body)`
  - `validate_plan_body(body)`
- `class Store`:
  - `Store(data_dir: str | None = None)`: loads snapshot + WAL from `data_dir` (default env `DATA_DIR` or `/app/data`). Thread-safe with an internal `RLock`.
  - `reset(body: dict) -> None`: validates full fixture strictly, replaces all state, writes snapshot atomically, truncates WAL. Raises `ApiError(422)` and changes nothing on invalid input.
  - `export_state() -> dict`: returns a JSON-serializable document with `"format": "exposure-stage1-export-v1"` and `"checksum"` (SHA-256 hex of the canonical payload) plus full state.
  - `import_state(doc) -> None`: verifies format, checksum, structure and invariants; swaps state and persists atomically. Any invalid document raises `ApiError(422, "validation_failed")` and changes nothing.
  - `caller_for_token(token) -> dict | None`: returns `{"kind": "feed"|"scanner"|"ops"|"team", "team_id": ...}` or `None`.
  - `caller_key(caller) -> str`: `"feed"`, `"scanner"`, `"ops"`, or `"team:<team_id>"`.
  - `get_deployment(deployment_id, caller) -> dict`: raises `ApiError(404, "not_found")` if unknown or another team's to a team.
  - `get_advisory(advisory_id) -> dict`: raises `ApiError(404, "not_found")` if unknown.
  - `list_exposures(caller, deployment_id=None, limit=100, after=None) -> dict`: returns `{"exposures": [...], "has_more": bool}`.
  - `summary() -> dict`: returns `{"day", "open_exposures", "overdue", "exploited_open", "risk"}`.
  - State-changing operations (each checks `stale_time` first, then state, persists to WAL before returning, and raises `ApiError` on refusal):
    - `add_release(data) -> dict` → `{"release": {...}}`
    - `add_advisory(data) -> dict` → `{"advisory": {...}}`
    - `flag_exploited(advisory_id, data) -> dict` → `{"advisory": {...}}`
    - `scan(deployment_id, data) -> dict` → `{"deployment": {...}}`
    - `change_deployment(deployment_id, data) -> dict` → `{"deployment": {...}}`
    - `create_token(data) -> dict` → `{"token": {...}}` (never echoes the token)
    - `create_plan(day, slots) -> dict` → `{"plan": {...}}`; calls `planner.build_plan(self, day, slots)`
  - Idempotency persistence: `get_idem(caller_key, key) -> dict | None`, `put_idem(caller_key, key, record: dict) -> None` (record has `path`, `body_hash`, `status`, `body`; appends + fsyncs WAL). Records are included in `export_state()` and restored by `import_state()`.
  - Planner read helpers (no lock mutation): `deployments` mapping, `advisories` mapping, `released_versions(package) -> list[str]`, `version_older(a, b) -> bool`, `covered(version, ranges) -> bool`, `open_exposure_rows() -> list[dict]`, `windowed(deployment_id, day) -> bool`, `exposure_weight(exposure_row, day) -> int`, `deployment_packages(deployment_id) -> dict[str, str]`.
- Persistence format: `snapshot.json` + `wal.jsonl` in the data directory. Reset/import write `snapshot.json.tmp` with `flush` + `os.fsync`, `os.replace`, and fsync the directory, then truncate `wal.jsonl`. Every accepted mutation and idempotency record appends one JSON line to `wal.jsonl` with `flush` + `os.fsync` before the response is sent. On load, read snapshot then replay WAL lines. The service must work with no outbound network.

### `planner.py`

- `build_plan(store, day: int, slots: int) -> list[dict]`: pure read-only function returning upgrades `{"deployment_id", "package", "version"}`. Must satisfy §1 rules 3 and 4 and §10. Must not mutate `store`.

### `http_api.py` / `app.py`

- `make_handler(store)` returns a `BaseHTTPRequestHandler` subclass. `app.py` starts `ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), make_handler(Store()))` with `daemon_threads = True` and `allow_reuse_address = True`.
- `http_api.py` owns: JSON parsing, strict error envelope `{"error": {"code": ..., "message": ...}}`, authentication (`Authorization: Bearer <token>`), permission checks, path-id existence checks, body validation via `core.validate_*`, query validation, idempotency handling, and response serialization.
- Check order per request (R36): token → caller permission → ids in path → body → repeated idempotency key → `stale_time` → state needed. HTTP performs the first four; `Store` checks `stale_time` first inside each mutating operation, then state.
- Idempotency applies to `POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`, `POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens`, `POST /plans`. Missing/empty/>200 char `Idempotency-Key` is `422 validation_failed` after body validation. Keys are scoped by `store.caller_key(caller)` so they survive token rotation. Body fingerprint is SHA-256 of canonical JSON (`sort_keys=True, separators=(",", ":")`). Same caller + key + path + body hash returns the stored status and body without changing state. Same caller + key with different path or body hash returns `409 idempotency_key_reuse`. Every response after the repeated-key check (including refusals such as `stale_time`, `unknown_release`, `already_*`, `token_taken`, `not_found` state errors) is stored via `store.put_idem` before sending.

## Spec interpretation decisions (no human input)

- `POST /tokens` accepts exactly one target among `role` (value `"feed"` or `"scanner"`), `feed` (must be `true`), `scanner` (must be `true`), or `team_id` (valid id). Unknown fields or more than one target are `422 validation_failed`. Response for feed/scanner is `{"token": {"role": "feed"|"scanner", "day": day}}`; for a team it is `{"token": {"team_id": ..., "day": day}}`; the token value is never echoed. (Spec §5 wording "exactly one of `role`, `feed` or `scanner`, and `team_id`" is resolved to cover the simulator's `role` form and the sample test's `role` form.)
- `GET /health` returns `200` with `{"status": "ok"}`.
- `GET /exposures` accepts only `deployment_id`, `limit`, `after`; unknown query parameters are `422 validation_failed`. `limit` must be an integer string 1..500 (default 100); `after` must be exactly two valid ids joined by `/`. Ordering is `(deployment_id, advisory_id)` string order; `after` is exclusive. `has_more` is true iff more rows remain after applying `limit`.
- A team calling `GET /exposures?deployment_id=...` for an unknown or another team's deployment gets `404 not_found`. `GET /deployments/{id}` and `GET /advisories/{id}`: unknown ids are `404`; another team's deployment is `404` to a team; feed/scanner are `403`.
- `exploited` on an exposure is true iff its advisory has an `exploited_day` (which can only be set at an accepted day ≤ highest accepted day). `overdue` is true iff highest accepted day > `fix_by`. `fix_by` is frozen at exposure open.
- Scans replace the deployment's running package map. An existing open exposure whose condition still holds keeps its `opened_day`/`fix_by` and updates `version` to the running version; if the condition stops holding it closes; if it later holds again it is a new exposure.
- Advisory publication opens exposures on the publication day for every deployment whose latest scan already runs the package at a version inside the ranges.
- `POST /_test/reset` body must contain exactly `teams`, `deployments`, `feed_token`, `scanner_token`, `ops_token`; teams entries exactly `team_id`, `token`; deployment entries exactly `deployment_id`, `team_id`, `criticality`, `windows`. All ids/tokens unique and non-empty; every deployment's `team_id` listed. Invalid body is `422` and changes nothing.
- `GET /_test/export` / `POST /_test/import` require no auth. Export includes format marker + checksum over canonical payload. Import rejects any document failing format, checksum, structure or invariant validation with `422 validation_failed` and leaves state unchanged.
- Persistence directory is `/app/data` in the image (created by Dockerfile); it is inside the container writable layer so it survives container restart and SIGKILL+start.
- Body validation rejects booleans where integers are required (`isinstance(x, bool)` is not accepted as an int).
- `GET /summary` and `GET /exposures` use current deployment criticality (changes take effect from their accepted day; since `stale_time` forbids out-of-order days, the latest accepted change is current).
