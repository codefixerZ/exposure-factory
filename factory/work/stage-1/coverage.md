# Stage 1 coverage, weakest first

138 requirements: 0 without a check, 0 never red, 82 not exercised by the shipped tests; 12/12 faults caught at a20bd4154c0527f9b7758ee1a61b5375873968ce

| R | Proof | Spec tests | In shipped tests | Requirement |
|---|---|---|---|---|
| R1 | only against empty-service | 1 | no | Source code, API documentation and schemas from existing products in this domain must not be used. |
| R3 | only against empty-service | 1 | no | Only the HTTP API is required. |
| R11 | only against empty-service | 1 | no | Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and starts the service witho |
| R12 | only against empty-service | 1 | no | The submitted `Dockerfile` is built, the resulting image is started with `-e PORT=<port>` and a port mapping,  |
| R13 | only against empty-service | 1 | no | CPU / 1-http |
| R14 | only against empty-service | 1 | no | Memory / 1-http |
| R15 | only against empty-service | 1 | no | Start to first healthy response / 1-http |
| R18 | only against empty-service | 1 | no | Per-request timeout / 1-http |
| R19 | only against empty-service | 1 | no | Outbound network / 1-http |
| R38 | only against empty-service | 1 | no | Code block: { ; "teams": [{"team_id": "t1", "token": "..."}], ; "deployments": [{"deployment_id": "d1", "team_ |
| R39 | only against empty-service | 1 | no | `criticality` is an integer from 1 to 5. |
| R40 | only against empty-service | 1 | no | `windows` is a non-empty list of distinct integers from 0 to 6. |
| R41 | only against empty-service | 1 | no | Every deployment's `team_id` is a listed team. |
| R44 | only against empty-service | 1 | no | A missing or unknown token is `401 unauthenticated`. |
| R45 | only against empty-service | 1 | no | A token that is known but not allowed to make the call is `403 forbidden`. |
| R48 | only against empty-service | 1 | no | Code block: POST /tokens ops ; {"team_id": "t1", "token": "...", "day": 12} ; → 200 {"token": {"team_id": "t1" |
| R52 | only against empty-service | 1 | no | The answer does not repeat the token. |
| R69 | only against empty-service | 1 | no | `last_scan_day` is `null` before the first scan. |
| R116 | only against empty-service | 1 | no | Vulnerability scanning, exploit detection, installing software and notifying people are out of scope. |
| R117 | only against empty-service | 1 | no | Teams and deployments all exist before they can be referenced. |
| R119 | only against empty-service | 1 | no | Runtime networking has no outbound access. |
| R118 | only against empty-service | 2 | no | Language, framework and storage are unrestricted. |
| R34 | only against empty-service | 1 | yes | `GET /health` returns `200` once the service is ready. |
| R43 | only against empty-service | 1 | yes | Every endpoint except `/health` and the `/_test/` endpoints requires `Authorization: Bearer <token>`. |
| R47 | only against empty-service | 1 | yes | Another team's deployment is `404 not_found` to a team, not `403`. |
| R55 | only against empty-service | 1 | yes | Code block: POST /advisories feed ; {"advisory_id": "A1", "package": "libz", ; "ranges": [{"introduced": "1.0. |
| R59 | only against empty-service | 1 | yes | Accepted: `201` with |
| R60 | only against empty-service | 1 | yes | Code block: {"advisory": {"advisory_id": "A1", "package": "libz", ; "ranges": [{"introduced": "1.0.0", "fixed" |
| R70 | only against empty-service | 1 | yes | Code block: POST /deployments/{deployment_id}/changes ops ; {"day": 20, "criticality": 5, "windows": [1, 4]} ; |
| R71 | only against empty-service | 1 | yes | A change carries `day` and at least one of `criticality` and `windows`, each as in §4. |
| R10 | red under a fault | 1 | no | 5. An exposure's fix-by day is set when the exposure opens and never changes. |
| R17 | red under a fault | 1 | no | Data volume / 1-http |
| R20 | red under a fault | 1 | no | State survives a restart of the container, including one that gives the process no chance to shut down: every  |
| R21 | red under a fault | 1 | no | **Days.** Every request that changes state carries `day`, an integer 0 or more. |
| R23 | red under a fault | 1 | no | A request whose `day` is lower than the highest `day` the service has accepted is refused with `409 stale_time |
| R25 | red under a fault | 1 | no | A day `d` is in a deployment's windows when `d mod 7` is one of its `windows`. |
| R26 | red under a fault | 1 | no | **Versions.** A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9 digits each, separate |
| R27 | red under a fault | 1 | no | Versions compare component by component, as numbers: `1.10.0` is newer than `1.9.0`. |
| R28 | red under a fault | 1 | no | Any other text where a version is expected is `422 validation_failed`. |
| R29 | red under a fault | 1 | no | **Ranges.** A range is `{"introduced": <version or null>, "fixed": <version or null>}`. |
| R30 | red under a fault | 1 | no | A version `v` is inside it when `introduced` is null or `v` is at least `introduced`, and `fixed` is null or ` |
| R31 | red under a fault | 1 | no | When both are versions, `introduced` is older than `fixed`. |
| R32 | red under a fault | 1 | no | **Names.** A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`. |
| R33 | red under a fault | 1 | no | Ids (`team_id`, `deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`. |
| R35 | red under a fault | 1 | no | Errors are `{"error": {"code": "<code>", "message": "<text>"}}` with the status given in this document. A malf |
| R36 | red under a fault | 1 | no | A request is checked in this order, and the first failure is the response: the token, what the caller may do,  |
| R42 | red under a fault | 1 | no | After a reset the highest accepted `day` is 0 and there are no releases, advisories, scans or plans. |
| R49 | red under a fault | 1 | no | The body names exactly one of `role`, `feed` or `scanner`, and `team_id`; anything else is `422 validation_fai |
| R50 | red under a fault | 1 | no | An unknown team is `404 not_found`. |
| R51 | red under a fault | 1 | no | A token that any caller holds or has held is `409 token_taken`. |
| R54 | red under a fault | 1 | no | Releasing a package and version that are already released is `409 already_released`. |
| R56 | red under a fault | 1 | no | `ranges` holds 1 to 10 ranges. |
| R58 | red under a fault | 1 | no | A known `advisory_id` is `409 already_exists`. |
| R62 | red under a fault | 1 | no | An advisory already flagged is `409 already_exploited`. |
| R63 | red under a fault | 1 | no | `GET /advisories/{advisory_id}` (ops) returns `{"advisory": {...}}`. |
| R65 | red under a fault | 1 | no | A package listed twice is `422 validation_failed`. |
| R66 | red under a fault | 1 | no | A package and version that have not been released is `409 unknown_release`. |
| R68 | red under a fault | 1 | no | `packages` is in package order. |
| R73 | red under a fault | 1 | no | A change does not move the fix-by day of an exposure already open. |
| R84 | red under a fault | 1 | no | A `deployment_id` that is unknown, or is another team's to a team, is `404 not_found`. |
| R85 | red under a fault | 1 | no | A `limit` outside its range or an `after` that is not two ids joined by `/` is `422 validation_failed`. |
| R89 | red under a fault | 1 | no | There is one plan per day: asking for a plan for a day that already has one is `409 already_planned`. |
| R101 | red under a fault | 1 | no | Repeating a request with the same key and the same body returns the first response again, status and body, and |
| R102 | red under a fault | 1 | no | The same key with a different body or on a different path is `409 idempotency_key_reuse`. |
| R103 | red under a fault | 1 | no | A repeat is recognised before the `stale_time` check, so a retry of an earlier request still returns its respo |
| R104 | red under a fault | 1 | no | A repeat is recognised after a restart of the container (§2). |
| R107 | red under a fault | 1 | no | An import of a document the service did not produce is `422 validation_failed` and changes nothing. |
| R108 | red under a fault | 1 | no | > For a plan, list each open exposure on a deployment whose windows include the plan's day > and which some re |
| R109 | red under a fault | 1 | no | Rank > them by weight on that day, highest first; on a tie, the lower `deployment_id`, then the > lower `advis |
| R110 | red under a fault | 1 | no | Take them in order: if the plan has no upgrade yet for that > deployment and package, add one to the oldest re |
| R111 | red under a fault | 1 | no | Stop when the plan has > `slots` upgrades or the list ends. |
| R113 | red under a fault | 1 | no | Which upgrades go on the plan is the service's decision. |
| R126 | red under a fault | 1 | no | Ops gives the feed, the scanner or a team a new token. |
| R127 | red under a fault | 1 | no | From then on the caller's old token is unknown and the new one acts as that caller. |
| R128 | red under a fault | 1 | no | A package exists once it has a release. |
| R131 | red under a fault | 1 | no | The scanner reports a deployment on the first day it sees a change in what it runs. |
| R133 | red under a fault | 1 | no | An exposure that closes and later holds again is a new exposure. |
| R134 | red under a fault | 1 | no | A quarter's **loss** is the sum, over its days, of the weights of the exposures that hold once that day's plan |
| R136 | red under a fault | 1 | no | That includes a first response that was a refusal. |
| R137 | red under a fault | 1 | no | After an import, the service behaves as the exporting one would have. |
| R138 | red under a fault | 1 | no | The format of the document is the service's own. |
| R16 | red under a fault | 2 | no | Concurrent requests / 1-http |
| R37 | red under a fault | 2 | no | `POST /_test/reset` replaces all state with the body below and returns `204`. An invalid body is `422 validati |
| R83 | red under a fault | 2 | no | Optional query parameters: `deployment_id` (only that deployment's), `limit` (1 to 500, default 100) and `afte |
| R106 | red under a fault | 2 | no | A successful import returns `204`. |
| R114 | red under a fault | 2 | no | The following apply to all operations, including concurrent requests and retries: |
| R115 | red under a fault | 2 | no | Days are integers and all arithmetic is exact. |
| R120 | red under a fault | 2 | no | Disk / 1-http |
| R135 | red under a fault | 2 | no | Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new token. |
| R105 | red under a fault | 3 | no | `GET /_test/export` returns a JSON document from which `POST /_test/import` restores the service: the teams, d |
| R2 | red under a fault | 1 | yes | Exposure is the backend that tracks which software an organization's deployments run, which published advisori |
| R4 | red under a fault | 1 | yes | The service does not run the fleet. |
| R5 | red under a fault | 1 | yes | A security feed publishes releases and advisories, a scanner reports what each deployment runs, and operations |
| R6 | red under a fault | 1 | yes | 1. What a deployment runs is what its latest scan reported. Nothing else changes it. |
| R22 | red under a fault | 1 | yes | The service takes the day from the request and never from its own clock. |
| R24 | red under a fault | 1 | yes | The highest accepted `day` rises only with a `200` or `201` response. |
| R46 | red under a fault | 1 | yes | ops / 1-core |
| R53 | red under a fault | 1 | yes | Code block: POST /releases feed ; {"package": "libz", "version": "1.2.0", "day": 0} ; → 201 {"release": {"pack |
| R57 | red under a fault | 1 | yes | `severity` is an integer from 0 to 100 and `likelihood` an integer from 0 to 1,000 (per mille). |
| R61 | red under a fault | 1 | yes | Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 9} ; → 200 {"advisory": {..., "exploited_d |
| R64 | red under a fault | 1 | yes | Code block: POST /deployments/{deployment_id}/scans scanner ; {"day": 4, "packages": [{"package": "libz", "ver |
| R67 | red under a fault | 1 | yes | Code block: GET /deployments/{deployment_id} team (own), ops ; {"deployment": {"deployment_id": "d1", "team_id |
| R72 | red under a fault | 1 | yes | From the change's `day` on, the deployment has the new values: its record, its weights (§11) and the plans ask |
| R76 | red under a fault | 1 | yes | Code block: {"deployment_id": "d1", "advisory_id": "A1", "package": "libz", "version": "1.0.0", ; "opened_day" |
| R77 | red under a fault | 1 | yes | `version` is the version the deployment runs. |
| R78 | red under a fault | 1 | yes | `fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to 69 and `+ 180` belo |
| R79 | red under a fault | 1 | yes | `exploited` is true once the advisory has an `exploited_day`. |
| R80 | red under a fault | 1 | yes | `overdue` is true when the highest accepted `day` is greater than `fix_by`. |
| R81 | red under a fault | 1 | yes | `GET /exposures` returns `{"exposures": [...], "has_more": bool}`: the open exposures in `deployment_id` order |
| R82 | red under a fault | 1 | yes | A team sees only its own deployments' exposures; ops sees all. |
| R86 | red under a fault | 1 | yes | Code block: POST /plans ops ; {"day": 7, "slots": 12} ; → 201 {"plan": {"day": 7, "slots": 12, ; "upgrades": [ |
| R87 | red under a fault | 1 | yes | `slots` is an integer from 0 to 1,000. |
| R92 | red under a fault | 1 | yes | Each deployment's team carries out the plan's upgrades for it on the plan's day, and the scanner reports the r |
| R96 | red under a fault | 1 | yes | `GET /summary` (ops) returns the fleet as of the highest accepted `day`: |
| R97 | red under a fault | 1 | yes | Code block: {"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14, "risk": 187400} |
| R98 | red under a fault | 1 | yes | `exploited_open` counts open exposures whose `exploited` is true. |
| R100 | red under a fault | 1 | yes | `POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`, `POST /deployments/{id}/scans`, `POST |
| R112 | red under a fault | 1 | yes | How well a quarter went is its loss (§11). |
| R121 | red under a fault | 1 | yes | Wherever names or ids give an order, they compare as strings, character by character. |
| R123 | red under a fault | 1 | yes | feed / 1-core |
| R124 | red under a fault | 1 | yes | scanner / 1-core |
| R125 | red under a fault | 1 | yes | team / 1-core |
| R129 | red under a fault | 1 | yes | The package need not have a release yet. |
| R130 | red under a fault | 1 | yes | The list replaces everything the deployment runs; an empty list means it runs nothing. |
| R132 | red under a fault | 1 | yes | What runs changes when a team carries out an upgrade from a plan, and when a team deploys on its own. |
| R7 | red under a fault | 2 | yes | 2. A deployment is exposed to an advisory exactly while it runs the advisory's package at a version inside one |
| R74 | red under a fault | 2 | yes | An exposure is one deployment exposed to one advisory (§1, rule 2). |
| R90 | red under a fault | 2 | yes | An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's version. |
| R91 | red under a fault | 2 | yes | A plan changes nothing a deployment runs (§1, rule 1). |
| R93 | red under a fault | 2 | yes | An open exposure's **weight** on day `d` is |
| R94 | red under a fault | 2 | yes | Code block: weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1) ; × (5 if d > fi |
| R95 | red under a fault | 2 | yes | with the criticality the deployment has on day `d` (§8). |
| R99 | red under a fault | 2 | yes | `risk` is the sum of the weights of the open exposures on that day. |
| R122 | red under a fault | 2 | yes | Ids and tokens are unique non-empty strings. |
| R9 | red under a fault | 3 | yes | 4. A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would close an open expo |
| R75 | red under a fault | 3 | yes | It opens on the day rule 2 starts to hold, through a scan or through the advisory's publication, and closes on |
| R8 | red under a fault | 4 | yes | 3. A plan upgrades only deployments whose windows include the plan's day, only packages the deployment runs, a |
| R88 | red under a fault | 5 | yes | The plan follows rules 3 and 4 of §1. |
