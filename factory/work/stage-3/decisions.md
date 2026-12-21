# Stage 3 decisions and interface contract (Lead; binding for all seats)

Stage 3 extends the stage-2 service (stage-2 contract: `factory/work/stage-2/decisions.md`, still in force; only the changes below are new). Files are disjoint:

| Item | Owner | Files owned |
|---|---|---|
| 3-core | Builder A | `stage-3/core.py`, `stage-3/versions.py`, `stage-3/tests/unit/test_core.py` |
| 3-graph | Builder B | `stage-3/graph.py`, `stage-3/tests/unit/test_graph.py` |
| 3-http | Builder B | `stage-3/app.py`, `stage-3/http_api.py`, `stage-3/dashboard.html`, `stage-3/Dockerfile`, `stage-3/RUN.md`, `stage-3/tests/unit/test_http.py`, `stage-3/tests/unit/test_dashboard.py` |
| 3-planner | Optimiser | `stage-3/planner.py`, `stage-3/tests/unit/test_planner.py` |
| 3-verify | Verifier | `stage-3/tests/spec/` (new files `test_s3_*.py` only; never edit shipped files), coverage, faults |

## graph.py (Builder B, pure functions, no I/O; delivered first, `3-graph`)

A "running" map is `dict[(ecosystem, package) -> version text]` for one deployment. `requires_of(ecosystem, package, version) -> list[{"package": str, "range": {...}}]` returns the `requires` of the release of that package whose version is the same version as `version` (`[]` when no such release or none). `covered(ecosystem, version, ranges) -> bool` is `Store.covered`.

- `via_map(running, requires_of) -> dict[(ecosystem, package) -> list[str]]`: for every package the deployment runs, its `via` list. An edge P -> Q exists when P's running release lists Q (same ecosystem as P) in `requires` and Q is in `running` (the requirement need not hold; "lists", not "holds"). A running package is top-level when it has no incoming edge from any other running package. `via(P)` = names of top-level packages from which P is reachable by following edges (zero or more), including P itself if top-level; ordered by string comparison of names (§3), no repeats; `[]` when none (e.g. all packages of a cycle).
- `requirements_hold(running_after, requires_of, covered, upgraded) -> bool`: rule 3's third sentence. `running_after` is the deployment's map after the upgrades are applied together; `upgraded` is a set of `(ecosystem, package)`. For every running package P and every requirement r in the release P now runs: r is checked when P is in `upgraded` or `(P's ecosystem, r.package)` is in `upgraded`; it holds when `(ecosystem, r.package)` is in `running_after` at a version inside `r.range` (`covered(ecosystem, version, [r.range])`). All checked requirements must hold.

## core.py (Builder A)

- Release body: optional `requires`; validation: list (`[]` allowed), at most 10 items, each exactly `{"package", "range"}`; `package` a valid package name, not the release's own package, at most once per release; `range` one §3 range in the release's ecosystem (as `validate_ranges` with one element); else `422 validation_failed`. Stored and shown as given (ranges as published); release record always has `requires` (`[]` default). The same request replayed gives the same response (§12).
- `Store.requires_of(ecosystem, package, version) -> list[dict]` as above (public, used by the planner and by `graph.py` callers). `Store.covered`, `same_version`, etc. unchanged.
- Every exposure view gains `via` (computed with `graph.via_map` on the deployment's packages; core imports `graph`). `via` is listed in the exposure record and ordered as in the spec example (`... "version", "via", ...` position is free; JSON object).
- As-of: `Store.list_exposures(..., as_of=None)`, `Store.summary(as_of=None)`, `Store.get_deployment(id, caller, as_of=None)`; `as_of` is already an `int` or `None` when core is called (http parses text). Core raises `422 validation_failed` when `as_of` is above the highest accepted `day` of the quarter or below the import floor (highest `day` recorded in a document imported from stage 2; 0 when none). The mechanism for history is Builder A's choice but it must survive restart (WAL/snapshot) and be exported by `GET /_test/export` in a form `POST /_test/import` of this service reads back (stage-3 export format; stage-1 and stage-2 exports still import). Request order of checks for `GET /exposures`: limit, after, then as_of (http does limit and after before calling core; core validates as_of range before 404 for an unknown deployment id? No: unknown deployment stays 404 as in stage 2; as_of range 422 is checked after the other query validations and before data lookup).
- `GET /deployments/{id}?as_of=` view: criticality and windows as of that day, `packages` of the latest scan up to that day, `last_scan_day` (int or null). `GET /deployments/{id}` without `as_of` is unchanged except as the stage-2 spec says (plus nothing new).
- Import of a stage-2 export: releases get `requires: []`; every package keeps its ecosystem; quarter continues; repeated-response (idempotency) records kept; import floor = highest day in the document.

## http (Builder B)

- `as_of` accepted on `GET /exposures`, `GET /summary`, `GET /deployments/{deployment_id}`; text must be a base-10 integer of digits only (no sign, no space, no empty); anything else `422 validation_failed` raised after `limit` and `after` validation; any value not representable (more than 9 digits) is `422`. Range check against the highest day is core's. Unknown query parameters stay rejected as in stage 2 (for `/summary` and `/deployments/{id}` only `as_of` is known).
- Pass `as_of` as `int`; keep ecosystem/limit/after semantics unchanged.
- Dashboard: no stage-3 change required; keep working with `via` present in records (ignore it).

## planner.py (Optimiser)

`build_plan(store, day, slots, policy=None)` signature unchanged. Use `store.requires_of`, `store.covered`, `store.released_versions`, etc. planner.py must not import graph.py (own private helpers; the Verifier cross-checks both with an independent oracle). `reference` policy = §14 policy with the stage-3 change (`A starting policy`). Commit `factory/work/stage-3/win-rule.md` before measuring. Objective: quarter loss on the stage-3 simulator `/Users/kojca/darkfactory-run/kickoff/challenges/exposure/test/world_3.py` (decision seeds 101,202,303,404,505 as in stage 2), default `improved` only if the win rule holds.

## Assumptions
- "A deployment's upgrades on one day are carried out at the same time" (R39): rule 3 is evaluated on the set of all upgrades of one deployment in the plan together.
- A requirement's range uses the spec's range semantics (introduced inclusive, fixed exclusive, missing introduced = from the oldest, per §3) in the ecosystem's order.
- 3-http: `/summary` and `/deployments/{id}` keep ignoring unknown query parameters as in stage 2 (only `as_of` is parsed; duplicate or bad `as_of` is 422); `/exposures` still rejects unknown ones (stage-2 §9, conservative).

## Builder A (3-core) assumptions
- History for `as_of` is kept per deployment (criticality/windows changes, scans with packages) and per exposure episode (opened day, version changes, closed day), updated in the same `_m_*` mutations the WAL replays; it is carried in the stage-3 export (`exposure-stage3-export-v1`, keys `history` and `import_floor`). Days are monotone (§3 `stale_time`), so the state at the end of day D is the last entry with day <= D (stage-1 §3, spec "Reading the past").
- Stage-2 and stage-1 exports import as a baseline at their highest day (`import_floor` = `highest_day` of the document); `as_of` below it is `422 validation_failed` (spec "Upgrades").
- `as_of` above the highest accepted day (or non-int) is `422 validation_failed`; in `list_exposures` it is checked after `limit`/`after` and before the unknown-`deployment_id` 404; in `get_deployment` the 404 for an unknown or foreign deployment comes first (stage-1 §1: ids in the path before the rest).
- `requires` is validated like an advisory range per element (both `introduced` and `fixed` keys present, `null` allowed) and shown as given; the release in `POST /releases` echoes `requires` (`[]` when absent).

## Optimiser (3-planner) assumptions
- R35 "stop when there is none": the reference keeps adding sets whose extra cost is zero (shared slots) even when the slots are all taken; only a set that needs a new slot is refused (spec §14 "stop when the plan has slots upgrades" is read in slots, as in stage 2).
- A requirement names a package of the holder's own ecosystem (spec "Requirements"); a same-named package in another ecosystem is a different package (matches `world_3.Quarter.broken`, keyed by `ecosystem/package`). `stage-3/tests/spec/test_s3_plans.py::test_s3_r13_r14_r15_r34_r35_randomized_rules_with_requirements` compares by bare name across ecosystems and fails for a plan the sim accepts.
- Latency: the improved bundle search has a wall-clock budget (`BUNDLE_BUDGET` 0.15 s); a search cut by the clock counts as "not found" there (only valid for optional bundles); rule 4 completion is never cut by the clock. After the first decision run showed timeouts on largest, only latency was changed (budget, per-exposure retry cache in `_complete`), then the whole decision run was repeated; first run kept in `runs/decision-first-timeouts.txt`.
- DEFAULT_POLICY = `improved` because the win rule holds in every one of the 9 decision cells (`runs/decision.txt`, `win_table.py`).
