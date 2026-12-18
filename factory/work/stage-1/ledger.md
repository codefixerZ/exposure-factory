# Stage 1 ledger

Spec: `/Users/kojca/darkfactory-run/kickoff/challenges/exposure/spec/stage-1.md` (112 requirement lines found by factory/bin/ledger; the Lead adds any it missed, see skipped.md, and assigns each to a work item).

Status: open | handed | done | reviewed | rejected | accepted

| R | Section | Requirement | Item | Owner | Status | Evidence |
|---|---|---|---|---|---|---|
| R1 | Exposure — Stage 1: what runs, what is exposed, what to patch | Source code, API documentation and schemas from existing products in this domain must not be used. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R2 | 1. Scope | Exposure is the backend that tracks which software an organization's deployments run, which published advisories that software is exposed to, and which upgrades to make each day with the maintenance time available. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R3 | 1. Scope | Only the HTTP API is required. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R4 | 1. Scope | The service does not run the fleet. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R5 | 1. Scope | A security feed publishes releases and advisories, a scanner reports what each deployment runs, and operations asks each day for a patch plan. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R6 | 1. Scope | 1. What a deployment runs is what its latest scan reported. Nothing else changes it. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R7 | 1. Scope | 2. A deployment is exposed to an advisory exactly while it runs the advisory's package at a version inside one of the advisory's ranges. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R8 | 1. Scope | 3. A plan upgrades only deployments whose windows include the plan's day, only packages the deployment runs, and only to a released version newer than the one it runs. It makes at most `slots` upgrades and at most one per deployment and package. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R9 | 1. Scope | 4. A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would close an open exposure. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R10 | 1. Scope | 5. An exposure's fix-by day is set when the exposure opens and never changes. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R11 | 2. Delivery and deployment | Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and starts the service without manual setup. | 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |
| R12 | 2. Delivery and deployment | The submitted `Dockerfile` is built, the resulting image is started with `-e PORT=<port>` and a port mapping, and only its HTTP behaviour is exercised. | 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |
| R13 | Resource limits | CPU \| 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |  |
| R14 | Resource limits | Memory \| 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |  |
| R15 | Resource limits | Start to first healthy response \| 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |  |
| R16 | Resource limits | Concurrent requests \| 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |  |
| R17 | Resource limits | Data volume \| 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |  |
| R18 | Resource limits | Per-request timeout \| 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |  |
| R19 | Resource limits | Outbound network \| 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |  |
| R20 | Resource limits | State survives a restart of the container, including one that gives the process no chance to shut down: every response the service has sent stays true after it. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R21 | 3. Days and versions | **Days.** Every request that changes state carries `day`, an integer 0 or more. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R22 | 3. Days and versions | The service takes the day from the request and never from its own clock. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R23 | 3. Days and versions | A request whose `day` is lower than the highest `day` the service has accepted is refused with `409 stale_time`, changing nothing. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R24 | 3. Days and versions | The highest accepted `day` rises only with a `200` or `201` response. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R25 | 3. Days and versions | A day `d` is in a deployment's windows when `d mod 7` is one of its `windows`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R26 | 3. Days and versions | **Versions.** A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9 digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing else. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R27 | 3. Days and versions | Versions compare component by component, as numbers: `1.10.0` is newer than `1.9.0`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R28 | 3. Days and versions | Any other text where a version is expected is `422 validation_failed`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R29 | 3. Days and versions | **Ranges.** A range is `{"introduced": <version or null>, "fixed": <version or null>}`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R30 | 3. Days and versions | A version `v` is inside it when `introduced` is null or `v` is at least `introduced`, and `fixed` is null or `v` is older than `fixed`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R31 | 3. Days and versions | When both are versions, `introduced` is older than `fixed`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R32 | 3. Days and versions | **Names.** A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R33 | 3. Days and versions | Ids (`team_id`, `deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R34 | 4. Runtime contract | `GET /health` returns `200` once the service is ready. | 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |
| R35 | 4. Runtime contract | Errors are `{"error": {"code": "<code>", "message": "<text>"}}` with the status given in this document. A malformed body, a missing field, a wrong type or a value out of range is `422 validation_failed`. A request body, or an object inside it, with a field that is not named for it is `422 validation_failed`. An unknown id in a path is `404 not_found`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R36 | 4. Runtime contract | A request is checked in this order, and the first failure is the response: the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state the request needs. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R37 | 4. Runtime contract | `POST /_test/reset` replaces all state with the body below and returns `204`. An invalid body is `422 validation_failed` and changes nothing. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R38 | 4. Runtime contract | Code block: { ; "teams": [{"team_id": "t1", "token": "..."}], ; "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]}], ; "feed_token": "...", "scanner_token": "...", "ops_token": "..." ; } | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R39 | 4. Runtime contract | `criticality` is an integer from 1 to 5. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R40 | 4. Runtime contract | `windows` is a non-empty list of distinct integers from 0 to 6. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R41 | 4. Runtime contract | Every deployment's `team_id` is a listed team. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R42 | 4. Runtime contract | After a reset the highest accepted `day` is 0 and there are no releases, advisories, scans or plans. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R43 | 5. Callers | Every endpoint except `/health` and the `/_test/` endpoints requires `Authorization: Bearer <token>`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R44 | 5. Callers | A missing or unknown token is `401 unauthenticated`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R45 | 5. Callers | A token that is known but not allowed to make the call is `403 forbidden`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R46 | 5. Callers | ops \| 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |  |
| R47 | 5. Callers | Another team's deployment is `404 not_found` to a team, not `403`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R48 | 5. Callers | Code block: POST /tokens ops ; {"team_id": "t1", "token": "...", "day": 12} ; → 200 {"token": {"team_id": "t1", "day": 12}} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R49 | 5. Callers | The body names exactly one of `role`, `feed` or `scanner`, and `team_id`; anything else is `422 validation_failed`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R50 | 5. Callers | An unknown team is `404 not_found`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R51 | 5. Callers | A token that any caller holds or has held is `409 token_taken`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R52 | 5. Callers | The answer does not repeat the token. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R53 | 6. Releases | Code block: POST /releases feed ; {"package": "libz", "version": "1.2.0", "day": 0} ; → 201 {"release": {"package": "libz", "version": "1.2.0", "day": 0}} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R54 | 6. Releases | Releasing a package and version that are already released is `409 already_released`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R55 | 7. Advisories | Code block: POST /advisories feed ; {"advisory_id": "A1", "package": "libz", ; "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], ; "severity": 75, "likelihood": 120, "day": 3} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R56 | 7. Advisories | `ranges` holds 1 to 10 ranges. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R57 | 7. Advisories | `severity` is an integer from 0 to 100 and `likelihood` an integer from 0 to 1,000 (per mille). | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R58 | 7. Advisories | A known `advisory_id` is `409 already_exists`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R59 | 7. Advisories | Accepted: `201` with | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R60 | 7. Advisories | Code block: {"advisory": {"advisory_id": "A1", "package": "libz", ; "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], ; "severity": 75, "likelihood": 120, ; "published_day": 3, "exploited_day": null}} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R61 | 7. Advisories | Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 9} ; → 200 {"advisory": {..., "exploited_day": 9}} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R62 | 7. Advisories | An advisory already flagged is `409 already_exploited`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R63 | 7. Advisories | `GET /advisories/{advisory_id}` (ops) returns `{"advisory": {...}}`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R64 | 8. Deployments and scans | Code block: POST /deployments/{deployment_id}/scans scanner ; {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]} ; → 200 {"deployment": {...}} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R65 | 8. Deployments and scans | A package listed twice is `422 validation_failed`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R66 | 8. Deployments and scans | A package and version that have not been released is `409 unknown_release`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R67 | 8. Deployments and scans | Code block: GET /deployments/{deployment_id} team (own), ops ; {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3, ; "windows": [0, 3], ; "packages": [{"package": "libz", "version": "1.0.0"}], ; "last_scan_day": 4}} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R68 | 8. Deployments and scans | `packages` is in package order. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R69 | 8. Deployments and scans | `last_scan_day` is `null` before the first scan. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R70 | 8. Deployments and scans | Code block: POST /deployments/{deployment_id}/changes ops ; {"day": 20, "criticality": 5, "windows": [1, 4]} ; → 200 {"deployment": {...}} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R71 | 8. Deployments and scans | A change carries `day` and at least one of `criticality` and `windows`, each as in §4. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R72 | 8. Deployments and scans | From the change's `day` on, the deployment has the new values: its record, its weights (§11) and the plans asked for after the change (§10) use them. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R73 | 8. Deployments and scans | A change does not move the fix-by day of an exposure already open. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R74 | 9. Exposures | An exposure is one deployment exposed to one advisory (§1, rule 2). | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R75 | 9. Exposures | It opens on the day rule 2 starts to hold, through a scan or through the advisory's publication, and closes on the day it stops holding. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R76 | 9. Exposures | Code block: {"deployment_id": "d1", "advisory_id": "A1", "package": "libz", "version": "1.0.0", ; "opened_day": 4, "fix_by": 34, "exploited": false, "overdue": false} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R77 | 9. Exposures | `version` is the version the deployment runs. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R78 | 9. Exposures | `fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to 69 and `+ 180` below 40. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R79 | 9. Exposures | `exploited` is true once the advisory has an `exploited_day`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R80 | 9. Exposures | `overdue` is true when the highest accepted `day` is greater than `fix_by`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R81 | 9. Exposures | `GET /exposures` returns `{"exposures": [...], "has_more": bool}`: the open exposures in `deployment_id` order, then `advisory_id`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R82 | 9. Exposures | A team sees only its own deployments' exposures; ops sees all. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R83 | 9. Exposures | Optional query parameters: `deployment_id` (only that deployment's), `limit` (1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues with the exposures that sort after it). | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R84 | 9. Exposures | A `deployment_id` that is unknown, or is another team's to a team, is `404 not_found`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R85 | 9. Exposures | A `limit` outside its range or an `after` that is not two ids joined by `/` is `422 validation_failed`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R86 | 10. Plans | Code block: POST /plans ops ; {"day": 7, "slots": 12} ; → 201 {"plan": {"day": 7, "slots": 12, ; "upgrades": [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]}} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R87 | 10. Plans | `slots` is an integer from 0 to 1,000. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R88 | 10. Plans | The plan follows rules 3 and 4 of §1. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R89 | 10. Plans | There is one plan per day: asking for a plan for a day that already has one is `409 already_planned`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R90 | 10. Plans | An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's version. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R91 | 10. Plans | A plan changes nothing a deployment runs (§1, rule 1). | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R92 | 10. Plans | Each deployment's team carries out the plan's upgrades for it on the plan's day, and the scanner reports the result (§8). | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R93 | 11. Risk and the quarter's loss | An open exposure's **weight** on day `d` is | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R94 | 11. Risk and the quarter's loss | Code block: weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1) ; × (5 if d > fix_by else 1) | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R95 | 11. Risk and the quarter's loss | with the criticality the deployment has on day `d` (§8). | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R96 | 11. Risk and the quarter's loss | `GET /summary` (ops) returns the fleet as of the highest accepted `day`: | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R97 | 11. Risk and the quarter's loss | Code block: {"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14, "risk": 187400} | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R98 | 11. Risk and the quarter's loss | `exploited_open` counts open exposures whose `exploited` is true. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R99 | 11. Risk and the quarter's loss | `risk` is the sum of the weights of the open exposures on that day. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R100 | 12. Retries | `POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`, `POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and `POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or invalid one is `422 validation_failed`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R101 | 12. Retries | Repeating a request with the same key and the same body returns the first response again, status and body, and changes nothing: no second release, advisory, scan, change or plan. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R102 | 12. Retries | The same key with a different body or on a different path is `409 idempotency_key_reuse`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R103 | 12. Retries | A repeat is recognised before the `stale_time` check, so a retry of an earlier request still returns its response. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R104 | 12. Retries | A repeat is recognised after a restart of the container (§2). | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R105 | 13. State transfer | `GET /_test/export` returns a JSON document from which `POST /_test/import` restores the service: the teams, deployments and tokens of the reset, every release, advisory, scan, change, new token, exposure and plan, the highest accepted `day`, and the completed responses of §12. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R106 | 13. State transfer | A successful import returns `204`. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R107 | 13. State transfer | An import of a document the service did not produce is `422 validation_failed` and changes nothing. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R108 | 14. A starting policy | > For a plan, list each open exposure on a deployment whose windows include the plan's day > and which some released version newer than the one the deployment runs would close. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R109 | 14. A starting policy | Rank > them by weight on that day, highest first; on a tie, the lower `deployment_id`, then the > lower `advisory_id`. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R110 | 14. A starting policy | Take them in order: if the plan has no upgrade yet for that > deployment and package, add one to the oldest released version newer than the one the > deployment runs that lies outside every range of that advisory. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R111 | 14. A starting policy | Stop when the plan has > `slots` upgrades or the list ends. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R112 | 14. A starting policy | How well a quarter went is its loss (§11). | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R113 | 1. Scope | Which upgrades go on the plan is the service's decision. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R114 | 1. Scope | The following apply to all operations, including concurrent requests and retries: | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R115 | 1. Scope | Days are integers and all arithmetic is exact. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R116 | 1. Scope | Vulnerability scanning, exploit detection, installing software and notifying people are out of scope. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R117 | 1. Scope | Teams and deployments all exist before they can be referenced. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R118 | 2. Delivery and deployment | Language, framework and storage are unrestricted. | 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |
| R119 | 2. Delivery and deployment | Runtime networking has no outbound access. | 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |
| R120 | Resource limits | Disk \| 1-http | builder-b | reviewed | 3f00dd61697525007f6e6d79334a936e0025d0cd; clean-copy test_http 43 passed |  |
| R121 | 3. Days and versions | Wherever names or ids give an order, they compare as strings, character by character. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R122 | 4. Runtime contract | Ids and tokens are unique non-empty strings. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R123 | 5. Callers | feed \| 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |  |
| R124 | 5. Callers | scanner \| 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |  |
| R125 | 5. Callers | team \| 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |  |
| R126 | 5. Callers | Ops gives the feed, the scanner or a team a new token. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R127 | 5. Callers | From then on the caller's old token is unknown and the new one acts as that caller. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R128 | 6. Releases | A package exists once it has a release. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R129 | 7. Advisories | The package need not have a release yet. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R130 | 8. Deployments and scans | The list replaces everything the deployment runs; an empty list means it runs nothing. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R131 | 8. Deployments and scans | The scanner reports a deployment on the first day it sees a change in what it runs. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R132 | 8. Deployments and scans | What runs changes when a team carries out an upgrade from a plan, and when a team deploys on its own. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R133 | 9. Exposures | An exposure that closes and later holds again is a new exposure. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R134 | 11. Risk and the quarter's loss | A quarter's **loss** is the sum, over its days, of the weights of the exposures that hold once that day's plan has been carried out. | 1-planner | optimiser | reviewed | 9e999d7cf0a1a05f951fa7c3ba401465a07545e0; default improved; 9 unit tests passed |
| R135 | 12. Retries | Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new token. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R136 | 12. Retries | That includes a first response that was a refusal. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R137 | 13. State transfer | After an import, the service behaves as the exporting one would have. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
| R138 | 13. State transfer | The format of the document is the service's own. | 1-core | builder-a | done | cc5c3f2e2793ad66de98cecb59a6ea08b8f45dcf |
