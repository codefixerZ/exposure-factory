# Stage 2 decisions and interface contract

## Architecture

The stage-2 service is the stage-1 Python 3.12 standard-library HTTP service extended with
ecosystems, yanks, freezes, stage-1 import compatibility and the dashboard. Four seats own
disjoint files:

| Work item | Owner | Files owned |
|---|---|---|
| `2-core` | Builder A | `stage-2/versions.py`, `stage-2/core.py`, `stage-2/tests/unit/test_core.py` |
| `2-http` | Builder B | `stage-2/app.py`, `stage-2/http_api.py`, `stage-2/Dockerfile`, `stage-2/RUN.md`, `stage-2/tests/unit/test_http.py` |
| `2-dashboard` | Builder B | `stage-2/dashboard.html`, `stage-2/tests/unit/test_dashboard.py` |
| `2-planner` | Optimiser | `stage-2/planner.py`, `stage-2/tests/unit/test_planner.py`, `factory/work/stage-2/win-rule.md` |

The Verifier owns `stage-2/tests/spec/**` and `factory/work/stage-2/review.md`, `faults/`,
`faults.json`, `coverage.md`, `readings/verifier.md`.

Builder B owns two items: implement and commit `2-dashboard` first (`dashboard.html`,
`tests/unit/test_dashboard.py`), post `DONE 2-dashboard <sha>`, then commit `2-http`
(`app.py`, `http_api.py`, `Dockerfile`, `RUN.md`, `tests/unit/test_http.py`) and post
`DONE 2-http <sha>`. `http_api.py` serves `dashboard.html` from the directory beside itself.

Builder A creates `stage-2/versions.py` first so that `core.py`, `planner.py` and the
Verifier can import the version rules while the rest of `2-core` is still in progress.

## Module interface (binding)

### `versions.py` (new, owned by `2-core`)

- `ECOSYSTEMS = ("plain", "wren", "heron", "crane")`.
- `validate_ecosystem(value) -> str`: returns the ecosystem; any value outside `ECOSYSTEMS`
  raises `ApiError(422, "validation_failed")`. Callers default a missing optional
  `ecosystem` field to `"plain"`.
- `parse_version(ecosystem, text) -> tuple`: validates `text` for `ecosystem` and returns a
  comparable order key. Raises `ApiError(422, "validation_failed")` if `text` is not a
  string, is not ASCII, is longer than 64 characters, or is not a version of that
  ecosystem. The exact ordering follows `world_2.py`'s `_wren`, `_heron`, `_crane` and
  `plain` rules (read the spec; do not import the simulator from product code).
- `compare_versions(ecosystem, left, right) -> int`: -1, 0 or 1 by that order.
- `version_older(ecosystem, left, right) -> bool`: `compare_versions(...) < 0`.
- `same_version(ecosystem, left, right) -> bool`: `compare_versions(...) == 0`.
- `covered(ecosystem, version, ranges) -> bool`: true when `version` is inside any range,
  with `introduced`/`fixed` parsed in `ecosystem`'s order (null bounds are unbounded;
  `introduced` inclusive, `fixed` exclusive).
- `validate_range(ecosystem, one) -> {"introduced", "fixed"}`: both bounds are validated in
  `ecosystem`; when both are present `introduced` must be strictly older than `fixed`.
- `sort_versions(ecosystem, versions) -> list[str]`: ascending in the ecosystem's order
  (stable for equal versions).

### `core.py`

Existing stage-1 exports stay: `ApiError`, `FORMAT` (stage-2 format constant), `Store`, and
the `validate_*` helpers. Changes:

- `FORMAT = "exposure-stage2-export-v1"`; `STAGE1_FORMAT = "exposure-stage1-export-v1"`.
- Validation helpers:
  - `validate_version(ecosystem, value) -> str` validates in the given ecosystem (max 64).
  - `validate_ranges(ecosystem, value) -> list[dict]` validates 1..10 ranges in that
    ecosystem.
  - `validate_release_body(body) -> {ecosystem, package, version, day}` (ecosystem optional,
    default `"plain"`).
  - `validate_advisory_body(body) -> {advisory_id, ecosystem, package, ranges, severity,
    likelihood, day}` (ecosystem optional, default `"plain"`; ranges validated in that
    ecosystem).
  - `validate_scan_body(body) -> {day, packages: [{ecosystem, package, version}]}`;
    `ecosystem` optional per entry (default `"plain"`); duplicate `(ecosystem, package)` is
    `422 validation_failed`; packages sorted by `(ecosystem, package)` string order.
  - `validate_yank_body(body) -> {ecosystem, package, version, day}` (ecosystem optional,
    default `"plain"`; version validated in that ecosystem).
  - `validate_freeze_body(body) -> {deployment_id, from, until, day}`: `deployment_id` valid
    id; `from`, `until`, `day` are integers >= 0; `from >= day`; `until >= from`.
  - Existing `validate_reset_body`, `validate_exploited_body`, `validate_change_body`,
    `validate_token_body`, `validate_plan_body` keep their stage-1 behavior.
- State model: every package is keyed internally by `(ecosystem, package)`. Releases keep
  the version text first released; versions compare by `same_version`, so releasing
  `heron 2.0.0` after `heron 2.0` is `409 already_released` and the stored/returned release
  text is the first one. Scans and plans keep the version text the request wrote.
- Records naming a package always include `"ecosystem"` beside `"package"` in responses:
  release, advisory, deployment packages, exposure rows, plan upgrades, yank.
- `deployment` view: `packages` is a list of `{ecosystem, package, version}` sorted by
  `(ecosystem, package)` string order. `GET /deployments/{id}` and scan responses use it.
- `exposure` view: includes `ecosystem` beside `package`; fields remain
  `deployment_id, advisory_id, ecosystem, package, version, opened_day, fix_by, exploited,
  overdue`; order remains `(deployment_id, advisory_id)`.
- `list_exposures(caller, deployment_id=None, ecosystem=None, limit=100, after=None)`:
  validates `ecosystem` if not `None` (must be in `ECOSYSTEMS`, else `ApiError(422,
  "validation_failed")`), filters to that ecosystem, and otherwise keeps stage-1 behavior.
- Yanks:
  - `Store.create_yank(data) -> {"yank": {ecosystem, package, version, day}}`.
  - Checks `stale_time` first, then state: version must be a released version of
    `(ecosystem, package)` (same version) else `ApiError(409, "unknown_release")`; already
    yanked (same version) else `ApiError(409, "already_yanked")`; otherwise records the
    yank and raises `highest_day` to `max(highest_day, day)`.
  - The response `version` is the release text as it was released (R55).
  - A yanked release remains a released version for scans (`unknown_release` is not raised
    for it; R89) and for existence checks, but is excluded from plan targets (R58).
- Freezes:
  - `Store.create_freeze(data, caller) -> {"freeze": {deployment_id, from, until, day}}`.
  - Checks `stale_time` first, then state: unknown deployment, or a team caller's
    non-owned deployment, raises `ApiError(404, "not_found")`; otherwise records the freeze
    and raises `highest_day` to `max(highest_day, day)`.
  - `Store.is_frozen(deployment_id, day) -> bool`: true when any freeze of the deployment
    has `from <= day <= until`.
  - `Store.eligible(deployment_id, day) -> bool`: `windowed(deployment_id, day)` and not
    frozen on `day`. Planner uses this for rule 3/4 eligibility (R64).
- Planner-facing helpers (binding for `2-planner`):
  - `store.deployments` property: dict deployment_id -> row (packages dict keyed by
    `(ecosystem, package)`).
  - `store.advisories` property: dict advisory_id -> row with `ecosystem`, `package`,
    `ranges`, `severity`, `likelihood`, `published_day`, `exploited_day`.
  - `store.deployment_packages(deployment_id) -> dict[(ecosystem, package), version]`.
  - `store.released_versions(ecosystem, package) -> list[str]`: released, **not yanked**,
    sorted ascending in the ecosystem's order (these are the legal plan targets).
  - `store.all_released_versions(ecosystem, package) -> list[str]`: all released versions
    (including yanked), sorted ascending, for lookups/tests.
  - `store.is_yanked(ecosystem, package, version) -> bool` (same version).
  - `store.version_older(ecosystem, left, right) -> bool`.
  - `store.same_version(ecosystem, left, right) -> bool`.
  - `store.covered(ecosystem, version, ranges) -> bool`.
  - `store.open_exposure_rows() -> list[dict]`: rows include `deployment_id, advisory_id,
    ecosystem, package, version, opened_day, fix_by, exploited, overdue`.
  - `store.windowed(deployment_id, day) -> bool` (windows only), `store.is_frozen(...)`,
    `store.eligible(...)`.
  - `store.exposure_weight(exposure_row, day) -> int` (unchanged formula, uses the
    deployment's current criticality and the advisory's severity/exploited_day/fix_by).
- `Store.create_plan(day, slots) -> {"plan": {day, slots, upgrades: [...]}}`: calls
  `planner.build_plan(self, day, slots)`; each upgrade is `{deployment_id, ecosystem,
  package, version}`; stores the plan with `ecosystem` on each upgrade.
- `Store.reset`, `export_state`, `import_state`:
  - Reset body shape is unchanged (no ecosystems in reset); deployments start running
    nothing; `highest_day` 0.
  - `export_state()` returns `{"format": "exposure-stage2-export-v1", "checksum":
    sha256(canonical(payload)), "payload": payload}` where canonical JSON is
    `json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)` and
    `payload` has exactly:
    - `fixture`: the reset fixture
    - `holdings`: list of `{deployment_id, team_id, criticality, windows, packages:
      [{ecosystem, package, version}], last_scan_day}`
    - `tokens`: list of `{token, caller}`
    - `used_tokens`: list of strings
    - `releases`: list of `{ecosystem, package, version}` (version as released)
    - `advisories`: list of advisory records including `ecosystem`
    - `exposures`: list of exposure records including `ecosystem`
    - `plans`: list of `{day, slots, upgrades: [{deployment_id, ecosystem, package,
      version}]}`
    - `yanks`: list of `{ecosystem, package, version, day}` (version as released)
    - `freezes`: list of `{deployment_id, from, until, day}`
    - `idem`: list of `{caller_key, key, record}` (record is the exact stored `{path,
      body_hash, status, body}`)
    - `highest_day`: int
  - `import_state(doc)` accepts a stage-2 document (validates format, checksum, strict
    structure and invariants) and also a stage-1 document (`format ==
    "exposure-stage1-export-v1"`): every package in a stage-1 document becomes `plain`,
    releases/advisories/exposures/plans/holdings are converted to the stage-2 shapes with
    `"ecosystem": "plain"`, yanks/freezes start empty, `highest_day` and all idempotency
    records are preserved verbatim. A repeated request after import returns the stored
    response body exactly as exported (including stage-1 bodies without ecosystem fields;
    R67). Any invalid document is `422 validation_failed` and changes nothing.
  - Persistence (snapshot + fsync WAL) covers ecosystems, yanks and freezes as well as all
    stage-1 state; WAL ops add `yank` and `freeze` and the existing ops carry ecosystem
    fields. State survives SIGKILL + restart.

### `http_api.py` / `app.py` / `Dockerfile` / `RUN.md`

- New routes:
  - `POST /yanks`, caller `feed`, body `core.validate_yank_body`, operation
    `store.create_yank`, success 200. Goes through `_mutating` (Idempotency-Key required,
    key scoped by `store.caller_key(caller)`, refusals stored; R57).
  - `POST /freezes`, callers `team` and `ops`, body `core.validate_freeze_body`, operation
    `lambda data: store.create_freeze(data, caller)`, success 201. Goes through `_mutating`
    (Idempotency-Key required, refusals stored; R62). A team may freeze only its own
    deployment (404 otherwise); ops may freeze any existing deployment (404 if unknown).
  - `GET /dashboard`, public (no token), returns `200` with `Content-Type: text/html;
    charset=utf-8` and the contents of `dashboard.html` from the directory beside
    `http_api.py`. R68.
- `GET /exposures` accepts one more optional query parameter `ecosystem` (must be one of
  `plain`, `wren`, `heron`, `crane`; empty or any other value is `422 validation_failed`; a
  duplicate query parameter is `422`; unknown query parameters remain `422`). Passes
  `ecosystem` to `store.list_exposures` (R13).
- `GET /_test/import` passes the parsed document to `store.import_state` (which accepts both
  stage-1 and stage-2 documents; R65-R67).
- Response sender supports raw HTML for `/dashboard` while all other responses remain JSON
  with the strict error envelope. `HEAD /dashboard` is not required.
- `Dockerfile` copies `app.py`, `http_api.py`, `core.py`, `planner.py`, `versions.py` and
  `dashboard.html` into `/app`; `RUN.md` documents stage 2.

### `planner.py`

- `build_plan(store, day, slots, policy=None) -> list[dict]`: pure read-only over the store
  helpers above; returns upgrades `{deployment_id, ecosystem, package, version}`.
- Slot cost of a list of upgrades: for each `plain` upgrade 1 slot; for non-plain
  upgrades, 1 slot per distinct `(ecosystem, package, canonical version key)` (versions
  that are the same version share one slot; R47-R52).
- Rules 3 and 4 (R50/R51) are checked with slot cost: at most `slots` slots, at most one
  upgrade per `(deployment_id, ecosystem, package)`, deployment `store.eligible(dep, day)`,
  package running, target released and not yanked and newer than running; if slot cost is
  less than `slots`, no open exposure on an eligible deployment without an existing
  `(deployment, ecosystem, package)` upgrade may have a legal closing upgrade.
- `reference` policy is stage-1 §14 adapted per R84/R85: consider open exposures on
  eligible deployments where some non-yanked released version newer than the running one
  closes the exposure; rank by weight on `day` descending, tie lower `deployment_id`, then
  lower `advisory_id`; walk in order and, when the plan has no upgrade yet for that
  `(deployment_id, ecosystem, package)`, add the oldest version that closes that exposure
  and keeps slot cost <= `slots`; skip exposures no such version can close and continue.
- `EXPOSURE_PLANNER` selects `reference` or `improved`; the default is chosen by the
  committed win rule in `factory/work/stage-2/win-rule.md` (as in stage 1). `improved` must
  pass the same rules 3/4 guard and fall back to `reference` if a candidate breaks them.

### `dashboard.html`

- One self-contained HTML page served by the service itself; no external hosts, fonts,
  scripts, images or stylesheets (R90).
- Exposes all required `data-testid`s (R69-R82): `dashboard-token`, `dashboard-open`,
  `dashboard-refresh`, `dashboard-error`, `summary-day`, `summary-open-exposures`,
  `summary-overdue`, `summary-exploited-open`, `summary-risk`, `exposures-ecosystem`,
  `exposures`, `exposure-{deployment_id}/{advisory_id}` and its `-package`, `-version`,
  `-due`, `-state` children.
- Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible (R83).
  On success, reads `GET /summary` and `GET /exposures?limit=50[&ecosystem=<value>]` with
  `Authorization: Bearer <token>`, shows the five summary fields as plain decimal
  integers, and renders the returned exposures in order (up to 50) with package text
  `"<ecosystem> <package>"`, version text, `fix_by` as a plain decimal integer, and state
  `exploited` if `exploited`, else `overdue` if `overdue`, else `open`.
- `exposures-ecosystem` is a `select` with exactly five options whose values are `""`,
  `plain`, `wren`, `heron`, `crane`; changing it after a successful open re-reads the
  matching exposures and shows them. `dashboard-refresh` re-reads the fleet keeping the
  token and the selected ecosystem.
- When the token is not the ops token (any non-200/network failure), `dashboard-error` is
  visible with a message and no part of the fleet (summary or exposure rows) is shown;
  otherwise `dashboard-error` is absent or hidden.

## Spec interpretation decisions (no human input)

- R84/R85 ("A starting policy") parallel stage-1 §14: they define the `reference` policy,
  which must implement the adapted §14 walk, but they are not a mandatory output policy;
  the default may be `improved` when the win rule selects it, provided every plan satisfies
  stage-1 rules 3/4 as amended by "Plans" (slots, yanks, freezes). Recorded from stage-2
  "A starting policy" and stage-1 §14.
- `ecosystem` is optional on release, advisory, scan package and yank bodies and defaults to
  `"plain"`; every response record that names a package carries `"ecosystem"`, including
  `"plain"`. An unknown ecosystem is `422 validation_failed`. Recorded from "Ecosystems".
- Version validation is per ecosystem, ASCII, at most 64 characters. "Same version" is
  canonical comparison; releases store the first released text, yank responses return that
  text, ranges store published text, scans/exposures store the latest scan's text, plans
  store the text the planner chose. Recorded from "Versions".
- A scan listing the same `(ecosystem, package)` twice is `422 validation_failed`; the same
  name in two ecosystems is allowed. Recorded from "Ecosystems" and stage-1 §8.
- `GET /exposures` ordering stays `(deployment_id, advisory_id)`; `ecosystem` filters the
  rows; an empty or unknown `ecosystem` value is `422 validation_failed`. Recorded from
  "Ecosystems" and stage-1 §9.
- `POST /yanks`: check order token -> permission -> body -> repeated key -> `stale_time` ->
  state; unknown (not released) is `409 unknown_release`; already yanked is `409
  already_yanked`; accepted yank raises `highest_day`; response is 200 with the release's
  original version text; yanked releases remain usable by scans and are excluded only from
  plan targets. Recorded from "Yanked releases" and stage-1 §3/§12.
- `POST /freezes`: check order token -> permission -> body -> repeated key -> `stale_time`
  -> state (deployment existence/ownership); team may freeze only its own deployment; ops
  any existing deployment; 404 for unknown or another team's; accepted freeze raises
  `highest_day`; response 201 echoes `{deployment_id, from, until, day}`; freeze affects
  plan eligibility only (not exposures, windows or scans). Recorded from "Freezes" and
  stage-1 §3/§12.
- Plan slot cost: `plain` upgrade = 1 slot each; non-plain upgrades of one
  `(ecosystem, package)` to the same version (canonical) = 1 slot together. Rule 4 is
  checked against slot cost. Recorded from "Plans".
- Import accepts both stage-2 export (`exposure-stage2-export-v1`) and stage-1 export
  (`exposure-stage1-export-v1`); stage-1 packages become `plain`; idempotency records are
  preserved verbatim so repeated responses (including stage-1-shaped bodies) are identical.
  Recorded from "Upgrades", stage-1 §13 and R67.
- `GET /dashboard` is public HTML; client-side rendering with `fetch` against same-origin
  `/summary` and `/exposures` is used; the dashboard shows the first 50 exposures of
  `GET /exposures` for the chosen ecosystem by requesting `limit=50`; on any error it
  clears and hides all summary/exposure elements and shows `dashboard-error`. Recorded from
  "Dashboard".
- Stage-1 behavior remains in force except for the explicit stage-2 changes; response
  objects may carry extra fields such as `ecosystem` (shipped checks compare named
  subsets). Recorded from stage-2 intro and R91.
