# Stage 4 decisions and interface contract (Lead; binding for all seats)

Stage 4 extends the stage-3 service (contracts of stages 2 and 3 in `factory/work/stage-2/decisions.md` and `factory/work/stage-3/decisions.md` stay in force; only changes below). Files are disjoint:

| Item | Owner | Files owned |
|---|---|---|
| 4-core | Builder A | `stage-4/core.py`, `stage-4/versions.py`, `stage-4/graph.py`, `stage-4/tests/unit/test_core.py`, `stage-4/tests/unit/test_graph.py` |
| 4-http | Builder B | `stage-4/app.py`, `stage-4/http_api.py`, `stage-4/dashboard.html`, `stage-4/Dockerfile`, `stage-4/RUN.md`, `stage-4/tests/unit/test_http.py`, `stage-4/tests/unit/test_dashboard.py` |
| 4-planner | Optimiser | `stage-4/planner.py`, `stage-4/tests/unit/test_planner.py` |
| 4-verify | Verifier | `stage-4/tests/spec/test_s4_*.py` (new files only), coverage, faults, review |

## core.py (Builder A)
Validators (called by http_api through `core.`, same style as `core.validate_exploited_body`): `validate_amendment_body(body)`, `validate_withdrawal_body(body)`, `validate_acceptance_body(body)`; `validate_exploited_body` gains optional `since` (int, not bool, 0..day; else 422).
Store methods (return the JSON-ready `{"advisory": ...}` / `{"acceptance": ...}` dict like the existing ones, raise the same error type as the existing ones):
- `amend_advisory(advisory_id, data)`, `withdraw_advisory(advisory_id, data)`, `flag_exploited(advisory_id, data)` (with `since`), `create_acceptance(data, caller)` -> 201 body, `scan(deployment_id, data)` (late scans: day may be up to 14 below the highest accepted day; stale_time otherwise).
- `list_exposures(caller, deployment_id=None, limit, after, as_of=None, known=None)` and `summary(as_of=None, known=None)`. `as_of`, `known` already `int` or `None` when core is called (http parses text). Core checks the range: `known` below `as_of` or above the highest accepted day (or, after an import of a stage-3 export, below the import floor) is `422 validation_failed`; `known` given with `as_of=None` is 422; order: limit, after, as_of, known, then the deployment 404 as in stage 3.
- `Store.accepted_on(deployment_id, advisory_id, day) -> bool`: an acceptance of that pair has `from <= day <= until`. Public, used by the planner. **Land acceptances and `accepted_on` first and post `NOTE accepted_on landed <sha>` to fab-optimiser,fab-lead.**
- Exposure records gain `accepted_until`; advisory records gain `amended_day` and `withdrawn_day`; acceptance record `{"deployment_id","advisory_id","from","until"}`.
- State per moment: requests are ordered by `day`, then acceptance order; late scans/amendments/flags change earlier days as known now. `known`: replay the accepted-request journal restricted to requests accepted before the first request with a `day` greater than `known` (in a scratch store; not persisted). Persistence, export/import and the idempotency table carry all new state; an import of a stage-3 export sets `import_floor`.
- Check order for new mutating endpoints is §4's: token, caller, path ids, body, repeated key (§12), stale_time, state (withdrawn 409 before already_exploited, before_publication, not_exposed).

## http (Builder B)
Routes: `POST /advisories/{id}/amendments` and `/withdrawal` (feed; Idempotency-Key required), `POST /acceptances` (team or ops; feed/scanner 403; Idempotency-Key required), team's own deployments: another team's deployment is 404 from core. `known` query parameter on `GET /exposures` and `GET /summary` only: base-10 digits only (as `as_of`), parsed after `as_of`; `known` without `as_of`: 422; duplicates: 422. `GET /deployments/{id}` ignores `known` as it ignores unknown parameters (stage-3 behaviour). Dashboard: no new requirement; it must keep working with the new record fields (`accepted_until`, `amended_day`, `withdrawn_day`) present; show accepted exposures as accepted when `accepted_until` is not null.

## planner.py (Optimiser)
`build_plan(store, day, slots, policy=None)` unchanged. An open exposure with `store.accepted_on(deployment_id, advisory_id, day)` true is left off the exposure list of both policies and does not count for rule 4 (no slot is spent on it, but upgrades chosen for other exposures that also happen to close it still count normally). Stage-4 objective: the quarter loss in `world_4.py` (kickoff test dir, read-only); commit `win-rule.md` for stage 4 before measuring. `improved` stays the default only if it wins under the same rule against `reference` (the starting policy).

## Assumptions (Lead)
- "Upgrades that fail" (R39, R40) needs no service behaviour beyond a scan reporting the unchanged state; it matters for tests and the planner objective.
- A request that is refused (4xx) never raises the highest accepted day (§3, stage 1).

## Assumptions (Builder A, 4-core)
- State is the replay of a baseline (empty fixture or imported stage-3 payload) plus the journal of accepted requests ordered by (day, acceptance seq); a scan below the highest day re-simulates its deployment; `known` replays the journal prefix in a scratch store (§3, §4, R17, R29).
- A late scan is stale when `day < max(highest_day - 14, known_floor)`; exactly 14 below is accepted (R22, R44).
- `fix_by` is computed at read time as `opened_day + offset(severity on the day read)` (R20).
- An exposure is a moment-based episode; one opened and closed on the same day is never visible; an acceptance belongs to the (deployment, advisory) pair, not to one episode (R35).
- Amendment ranges are re-validated against the advisory's own ecosystem in the Store; check order: validation, stale_time, 404, withdrawn (R6).
- Flag order of 409s: withdrawn, already_exploited, before_publication; acceptance: stale_time, 404, not_exposed.
- `known` at or above the highest accepted day reads the live store; `known` given without `as_of` is 422.
- Import of a stage-1/2/3 document sets `known_floor` and the as_of floor to the highest day of the document (R44, decisions: "import sets import_floor"); a stage-4 export carries its own floors, baseline and journal unchanged.
- Late scan bound (R22, V22.1): gap = highest accepted day - scan day; gap <= 14 is accepted, gap 15 is 409 stale_time (spec: "up to 14 lower").

## Optimiser (4-planner) assumptions
- `accepted_on(dep, adv, day)` is called once per open exposure row in `_exposures`; the guard's rule-4 recount uses the same list, so accepted exposures do not count for rule 4 and a plan that happens to close one is still valid (R38, R45; stage-4 decisions "planner.py").
- `improved` moves to the newest release of the same coverage class; spec §14 "a starting point, not a requirement" allows it (Verifier's plan tests accept any version outside the range, cb7fb95).
- Speed only, no change to answers: when the slots are full `_complete` skips exposures whose package has no shared-slot group in the plan (they cannot join at zero extra cost), the singles loop checks legality only for a candidate that would be the best, the bundle ranking runs under the bundle deadline (BUNDLE_BUDGET 0.15 -> 0.1 s), and the garbage collector is paused for one call. Cause: 7000 open exposures late in the largest interrupted quarter took the slowest improved call to 0.95 s and one POST /plans over 1 s under 3 parallel runs; after the change 0.56 s. The pruning leaves the reference's answers byte-identical (checked on four medium cells).
- Decision seed 404 largest interrupted was used to find that slowness (timing only; no loss-based tuning on decision seeds).
