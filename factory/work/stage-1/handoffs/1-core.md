# HANDOFF 1-core

## Task

@codefixer.z/fab-lead You are the lead seat for our factory. Build all four stages of the track, coordinating the other seats and keeping
every stage in its own complete, buildable folder.

Kickoff checkout: /Users/kojca/darkfactory-run/kickoff
Track: exposure
Result repository: /Users/kojca/darkfactory-run/exposure-final

Specs: /Users/kojca/darkfactory-run/kickoff/challenges/exposure/spec/stage-1.md, stage-2.md, stage-3.md and stage-4.md
Folder layout in the result repository: stage-1/, stage-2/, stage-3/, stage-4/. Each needs its own Dockerfile, RUN.md
and source.

Build each stage from its own spec, starting from the previous stage's code. Read a spec only when its stage starts. Do
not change a stage folder once the next spec is open. Run one check at a time. Nobody will answer questions: resolve
choices from the spec and record them. Finish with your final report.

## Spec

# Exposure — Stage 1: what runs, what is exposed, what to patch

This stage defines the initial service and its API.

Work from the requirements in this document. Source code, API documentation and schemas from
existing products in this domain must not be used.

## 1. Scope

Exposure is the backend that tracks which software an organization's deployments run, which
published advisories that software is exposed to, and which upgrades to make each day with
the maintenance time available. Only the HTTP API is required.

The service does not run the fleet. A security feed publishes releases and advisories, a
scanner reports what each deployment runs, and operations asks each day for a patch plan.
Which upgrades go on the plan is the service's decision.

The following apply to all operations, including concurrent requests and retries:

1. What a deployment runs is what its latest scan reported. Nothing else changes it.
2. A deployment is exposed to an advisory exactly while it runs the advisory's package at a
   version inside one of the advisory's ranges.
3. A plan upgrades only deployments whose windows include the plan's day, only packages the
   deployment runs, and only to a released version newer than the one it runs. It makes at
   most `slots` upgrades and at most one per deployment and package.
4. A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would
   close an open exposure.
5. An exposure's fix-by day is set when the exposure opens and never changes.

Days are integers and all arithmetic is exact. Vulnerability scanning, exploit detection,
installing software and notifying people are out of scope. Teams and deployments all exist
before they can be referenced.

## 2. Delivery and deployment

Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and
starts the service without manual setup. Language, framework and storage are unrestricted.

The submitted `Dockerfile` is built, the resulting image is started with `-e PORT=<port>`
and a port mapping, and only its HTTP behaviour is exercised. Runtime networking has no
outbound access.

### Resource limits

| Limit | Value |
|---|---|
| CPU | 2 vCPU |
| Memory | 3 GiB |
| Start to first healthy response | 60 s |
| Concurrent requests | up to 50 in flight |
| Data volume | up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days |
| Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`) |
| Outbound network | available during `docker build`, **none at run time** |
| Disk | kept across a restart of the container |

State survives a restart of the container, including one that gives the process no chance to
shut down: every response the service has sent stays true after it.

## 3. Days and versions

**Days.** Every request that changes state carries `day`, an integer 0 or more. The service
takes the day from the request and never from its own clock. A request whose `day` is lower
than the highest `day` the service has accepted is refused with `409 stale_time`, changing
nothing. The highest accepted `day` rises only with a `200` or `201` response. A day `d` is
in a deployment's windows when `d mod 7` is one of its `windows`.

**Versions.** A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9
digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing
else. Versions compare component by component, as numbers: `1.10.0` is newer than `1.9.0`.
Any other text where a version is expected is `422 validation_failed`.

**Ranges.** A range is `{"introduced": <version or null>, "fixed": <version or null>}`. A
version `v` is inside it when `introduced` is null or `v` is at least `introduced`, and
`fixed` is null or `v` is older than `fixed`. When both are versions, `introduced` is older
than `fixed`.

**Names.** A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`. Ids (`team_id`,
`deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`. Wherever names or ids
give an order, they compare as strings, character by character.

## 4. Runtime contract

- `GET /health` returns `200` once the service is ready.
- Errors are `{"error": {"code": "<code>", "message": "<text>"}}` with the status given in
  this document. A malformed body, a missing field, a wrong type or a value out of range is
  `422 validation_failed`. A request body, or an object inside it, with a field that is not
  named for it is `422 validation_failed`. An unknown id in a path is `404 not_found`.
- A request is checked in this order, and the first failure is the response: the token, what
  the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3),
  then the state the request needs.
- `POST /_test/reset` replaces all state with the body below and returns `204`. An invalid
  body is `422 validation_failed` and changes nothing.

```json
{
  "teams":       [{"team_id": "t1", "token": "..."}],
  "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]}],
  "feed_token": "...", "scanner_token": "...", "ops_token": "..."
}
```

Ids and tokens are unique non-empty strings. `criticality` is an integer from 1 to 5.
`windows` is a non-empty list of distinct integers from 0 to 6. Every deployment's `team_id`
is a listed team. After a reset the highest accepted `day` is 0 and there are no releases,
advisories, scans or plans.

## 5. Callers

Every endpoint except `/health` and the `/_test/` endpoints requires
`Authorization: Bearer <token>`. A missing or unknown token is `401 unauthenticated`. A token
that is known but not allowed to make the call is `403 forbidden`.

| Caller | May |
|---|---|
| feed | publish releases and advisories; flag an advisory exploited |
| scanner | report scans |
| team | read its own deployments and their exposures |
| ops | ask for plans; change deployments; give new tokens; read every deployment, exposure and advisory, and the summary |

Another team's deployment is `404 not_found` to a team, not `403`.

```
POST /tokens      ops
{"team_id": "t1", "token": "...", "day": 12}
→ 200 {"token": {"team_id": "t1", "day": 12}}
```

Ops gives the feed, the scanner or a team a new token. The body names exactly one of `role`,
`feed` or `scanner`, and `team_id`; anything else is `422 validation_failed`. An unknown
team is `404 not_found`. A token that any caller holds or has held is `409 token_taken`.
From then on the caller's old token is unknown and the new one acts as that caller. The
answer does not repeat the token.

## 6. Releases

```
POST /releases        feed
{"package": "libz", "version": "1.2.0", "day": 0}
→ 201 {"release": {"package": "libz", "version": "1.2.0", "day": 0}}
```

A package exists once it has a release. Releasing a package and version that are already
released is `409 already_released`.

## 7. Advisories

```
POST /advisories      feed
{"advisory_id": "A1", "package": "libz",
 "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
 "severity": 75, "likelihood": 120, "day": 3}
```

`ranges` holds 1 to 10 ranges. `severity` is an integer from 0 to 100 and `likelihood` an
integer from 0 to 1,000 (per mille). The package need not have a release yet. A known
`advisory_id` is `409 already_exists`. Accepted: `201` with

```json
{"advisory": {"advisory_id": "A1", "package": "libz",
              "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
              "severity": 75, "likelihood": 120,
              "published_day": 3, "exploited_day": null}}
```

```
POST /advisories/{advisory_id}/exploited      feed
{"day": 9}
→ 200 {"advisory": {..., "exploited_day": 9}}
```

An advisory already flagged is `409 already_exploited`. `GET /advisories/{advisory_id}`
(ops) returns `{"advisory": {...}}`.

## 8. Deployments and scans

```
POST /deployments/{deployment_id}/scans      scanner
{"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]}
→ 200 {"deployment": {...}}
```

The list replaces everything the deployment runs; an empty list means it runs nothing. A
package listed twice is `422 validation_failed`. A package and version that have not been
released is `409 unknown_release`.

```
GET /deployments/{deployment_id}       team (own), ops
{"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                "windows": [0, 3],
                "packages": [{"package": "libz", "version": "1.0.0"}],
                "last_scan_day": 4}}
```

`packages` is in package order. `last_scan_day` is `null` before the first scan.

```
POST /deployments/{deployment_id}/changes      ops
{"day": 20, "criticality": 5, "windows": [1, 4]}
→ 200 {"deployment": {...}}
```

A change carries `day` and at least one of `criticality` and `windows`, each as in §4. From
the change's `day` on, the deployment has the new values: its record, its weights (§11) and
the plans asked for after the change (§10) use them. A change does not move the fix-by day
of an exposure already open.

The scanner reports a deployment on the first day it sees a change in what it runs. What
runs changes when a team carries out an upgrade from a plan, and when a team deploys on its
own.

## 9. Exposures

An exposure is one deployment exposed to one advisory (§1, rule 2). It opens on the day
rule 2 starts to hold, through a scan or through the advisory's publication, and closes on
the day it stops holding. An exposure that closes and later holds again is a new exposure.

```json
{"deployment_id": "d1", "advisory_id": "A1", "package": "libz", "version": "1.0.0",
 "opened_day": 4, "fix_by": 34, "exploited": false, "overdue": false}
```

- `version` is the version the deployment runs.
- `fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to
  69 and `+ 180` below 40.
- `exploited` is true once the advisory has an `exploited_day`.
- `overdue` is true when the highest accepted `day` is greater than `fix_by`.

`GET /exposures` returns `{"exposures": [...], "has_more": bool}`: the open exposures in
`deployment_id` order, then `advisory_id`. A team sees only its own deployments' exposures;
ops sees all. Optional query parameters: `deployment_id` (only that deployment's), `limit`
(1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues
with the exposures that sort after it). A `deployment_id` that is unknown, or is another
team's to a team, is `404 not_found`. A `limit` outside its range or an `after` that is not
two ids joined by `/` is `422 validation_failed`.

## 10. Plans

```
POST /plans           ops
{"day": 7, "slots": 12}
→ 201 {"plan": {"day": 7, "slots": 12,
                "upgrades": [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]}}
```

`slots` is an integer from 0 to 1,000. The plan follows rules 3 and 4 of §1. There is one
plan per day: asking for a plan for a day that already has one is `409 already_planned`.

An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's
version. A plan changes nothing a deployment runs (§1, rule 1). Each deployment's team
carries out the plan's upgrades for it on the plan's day, and the scanner reports the
result (§8).

## 11. Risk and the quarter's loss

An open exposure's **weight** on day `d` is

```
weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1)
                                × (5 if d > fix_by else 1)
```

with the criticality the deployment has on day `d` (§8).

`GET /summary` (ops) returns the fleet as of the highest accepted `day`:

```json
{"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14, "risk": 187400}
```

`exploited_open` counts open exposures whose `exploited` is true. `risk` is the sum of the
weights of the open exposures on that day.

A quarter's **loss** is the sum, over its days, of the weights of the exposures that hold
once that day's plan has been carried out.

## 12. Retries

`POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`,
`POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and
`POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or
invalid one is `422 validation_failed`.

Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new
token. Repeating a request with the same key and the same body returns the first response
again, status and body, and changes nothing: no second release, advisory, scan, change or
plan. That includes a first response that was a refusal. The same key with a different body
or on a different path is `409 idempotency_key_reuse`. A repeat is recognised before the
`stale_time` check, so a retry of an earlier request still returns its response.

A repeat is recognised after a restart of the container (§2).

## 13. State transfer

`GET /_test/export` returns a JSON document from which `POST /_test/import` restores the
service: the teams, deployments and tokens of the reset, every release, advisory, scan,
change, new token, exposure and plan, the highest accepted `day`, and the completed
responses of §12. A successful import returns `204`. After an import, the service behaves as
the exporting one would have. The format of the document is the service's own. An import of
a document the service did not produce is `422 validation_failed` and changes nothing.

## 14. A starting policy

The following policy satisfies this document. It is a starting point, not a requirement.

> For a plan, list each open exposure on a deployment whose windows include the plan's day
> and which some released version newer than the one the deployment runs would close. Rank
> them by weight on that day, highest first; on a tie, the lower `deployment_id`, then the
> lower `advisory_id`. Take them in order: if the plan has no upgrade yet for that
> deployment and package, add one to the oldest released version newer than the one the
> deployment runs that lies outside every range of that advisory. Stop when the plan has
> `slots` upgrades or the list ends.

How well a quarter went is its loss (§11). A service that plans better than this policy ends
the same quarter with a lower one.

## Work item

- Item: `1-core`
- Owner: builder-a
- Base commit: `a9dc0d13e69fb54dc8f8afe423d3f08b854480f8` (check `git log -1` shows this or a descendant; use `git pull`-free shared checkout; commit only your owned files)
- Goal: Implement the stage-1 domain store, strict validation, exposures, risk summary, persistence (snapshot + WAL, crash-safe), idempotency records, reset, and export/import in `stage-1/core.py`; add unit tests in `stage-1/tests/unit/test_core.py`. Do not create or edit any other product file. HTTP routes are owned by 1-http; the planner is owned by 1-planner.
- Files owned: `stage-1/core.py`, `stage-1/tests/unit/test_core.py` (plus `stage-1/tests/unit/__init__.py` only if needed).
- R-ids it must satisfy (111): R1-R7, R10, R20-R33, R35-R45, R47-R87, R89, R91-R107, R113-R117, R121-R122, R126-R133, R135-R138
- Interface contract: Follow the binding `core.py` interface in `factory/work/stage-1/decisions.md` exactly; Builder B imports it.

## Done means

1. Every R-id above is implemented in your owned files and covered by your unit tests; run your unit tests with `factory/.venv/env/bin/python -m pytest <your test file>` and quote exit code + pass/fail counts.
2. `factory/bin/trivial-tests stage-1/tests/unit` (or your test file) reports no trivial test.
3. Your number readings are committed at `factory/work/stage-1/readings/builder-a.md` in the required format (`V12.1 | <= | 30 | seconds | what it applies to`) for every number belonging to your R-ids, written independently before reading anyone else's readings. Numbers and source sentences for your R-ids:

**R21** **Days.** Every request that changes state carries `day`, an integer 0 or more.
- V21.1 `0` or more.

**R25** A day `d` is in a deployment's windows when `d mod 7` is one of its `windows`.
- V25.1 `7` ` is one

**R26** **Versions.** A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9 digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing else.
- V26.1 `three` non-negative integers of
- V26.2 `9` digits each, separated
- V26.3 `zero` (`0` itself is
- V26.4 `0` ` itself is

**R32** **Names.** A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`.
- V32.1 `9` ][a-z0-9-]{0,63}$`.
- V32.2 `9` -]{0,63}$`.
- V32.3 `0` ,63}$`.
- V32.4 `63` }$`.

**R33** Ids (`team_id`, `deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`.
- V33.1 `1` ,64}$`.
- V33.2 `64` }$`.

**R36** A request is checked in this order, and the first failure is the response: the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state the request needs.
- V36.1 `12` ), `stale_time` (§3),
- V36.2 `3` ), then the

**R38** Code block: { ; "teams": [{"team_id": "t1", "token": "..."}], ; "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]}], ; "feed_token": "...", "scanner_token": "...", "ops_token": "..." ; }
- V38.1 `3` , "windows": [0,
- V38.2 `0` , 3]}], ;
- V38.3 `3` ]}], ; "feed_token":

**R39** `criticality` is an integer from 1 to 5.
- V39.1 `1` to 5.
- V39.2 `5` .

**R40** `windows` is a non-empty list of distinct integers from 0 to 6.
- V40.1 `0` to 6.
- V40.2 `6` .

**R42** After a reset the highest accepted `day` is 0 and there are no releases, advisories, scans or plans.
- V42.1 `0` and there are

**R48** Code block: POST /tokens ops ; {"team_id": "t1", "token": "...", "day": 12} ; → 200 {"token": {"team_id": "t1", "day": 12}}
- V48.1 `12` } ; →
- V48.2 `200` {"token": {"team_id": "t1",
- V48.3 `12` }}

**R53** Code block: POST /releases feed ; {"package": "libz", "version": "1.2.0", "day": 0} ; → 201 {"release": {"package": "libz", "version": "1.2.0", "day": 0}}
- V53.1 `0` } ; →
- V53.2 `201` {"release": {"package": "libz",
- V53.3 `0` }}

**R55** Code block: POST /advisories feed ; {"advisory_id": "A1", "package": "libz", ; "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], ; "severity": 75, "likelihood": 120, "day": 3}
- V55.1 `75` , "likelihood": 120,
- V55.2 `120` , "day": 3}
- V55.3 `3` }

**R56** `ranges` holds 1 to 10 ranges.
- V56.1 `1` to 10 ranges.
- V56.2 `10` ranges.

**R57** `severity` is an integer from 0 to 100 and `likelihood` an integer from 0 to 1,000 (per mille).
- V57.1 `0` to 100 and
- V57.2 `100` and `likelihood` an
- V57.3 `0` to 1,000 (per
- V57.4 `1,000` (per mille).

**R60** Code block: {"advisory": {"advisory_id": "A1", "package": "libz", ; "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], ; "severity": 75, "likelihood": 120, ; "published_day": 3, "exploited_day": null}}
- V60.1 `75` , "likelihood": 120,
- V60.2 `120` , ; "published_day":
- V60.3 `3` , "exploited_day": null}}

**R61** Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 9} ; → 200 {"advisory": {..., "exploited_day": 9}}
- V61.1 `9` } ; →
- V61.2 `200` {"advisory": {..., "exploited_day":
- V61.3 `9` }}

**R64** Code block: POST /deployments/{deployment_id}/scans scanner ; {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]} ; → 200 {"deployment": {...}}
- V64.1 `4` , "packages": [{"package":
- V64.2 `200` {"deployment": {...}}

**R65** A package listed twice is `422 validation_failed`.
- V65.1 `twice` is `422 validation_failed`.

**R67** Code block: GET /deployments/{deployment_id} team (own), ops ; {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3, ; "windows": [0, 3], ; "packages": [{"package": "libz", "version": "1.0.0"}], ; "last_scan_day": 4}}
- V67.1 `3` , ; "windows":
- V67.2 `0` , 3], ;
- V67.3 `3` ], ; "packages":
- V67.4 `4` }}

**R70** Code block: POST /deployments/{deployment_id}/changes ops ; {"day": 20, "criticality": 5, "windows": [1, 4]} ; → 200 {"deployment": {...}}
- V70.1 `20` , "criticality": 5,
- V70.2 `5` , "windows": [1,
- V70.3 `1` , 4]} ;
- V70.4 `4` ]} ; →
- V70.5 `200` {"deployment": {...}}

**R71** A change carries `day` and at least one of `criticality` and `windows`, each as in §4.
- V71.1 `4` .

**R72** From the change's `day` on, the deployment has the new values: its record, its weights (§11) and the plans asked for after the change (§10) use them.
- V72.1 `11` ) and the
- V72.2 `10` ) use them.

**R74** An exposure is one deployment exposed to one advisory (§1, rule 2).
- V74.1 `1` , rule 2).
- V74.2 `2` ).

**R75** It opens on the day rule 2 starts to hold, through a scan or through the advisory's publication, and closes on the day it stops holding.
- V75.1 `2` starts to hold,

**R76** Code block: {"deployment_id": "d1", "advisory_id": "A1", "package": "libz", "version": "1.0.0", ; "opened_day": 4, "fix_by": 34, "exploited": false, "overdue": false}
- V76.1 `4` , "fix_by": 34,
- V76.2 `34` , "exploited": false,

**R78** `fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to 69 and `+ 180` below 40.
- V78.1 `7` ` for `severity`
- V78.2 `90` or more, `+
- V78.3 `30` ` for 70
- V78.4 `70` to 89, `+
- V78.5 `89` , `+ 90`
- V78.6 `90` ` for 40
- V78.7 `40` to 69 and
- V78.8 `69` and `+ 180`
- V78.9 `180` ` below 40.
- V78.10 `40` .

**R83** Optional query parameters: `deployment_id` (only that deployment's), `limit` (1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues with the exposures that sort after it).
- V83.1 `1` to 500, default
- V83.2 `500` , default 100)
- V83.3 `100` ) and `after`

**R85** A `limit` outside its range or an `after` that is not two ids joined by `/` is `422 validation_failed`.
- V85.1 `two` ids joined by

**R86** Code block: POST /plans ops ; {"day": 7, "slots": 12} ; → 201 {"plan": {"day": 7, "slots": 12, ; "upgrades": [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]}}
- V86.1 `7` , "slots": 12}
- V86.2 `12` } ; →
- V86.3 `201` {"plan": {"day": 7,
- V86.4 `7` , "slots": 12,
- V86.5 `12` , ; "upgrades":

**R87** `slots` is an integer from 0 to 1,000.
- V87.1 `0` to 1,000.
- V87.2 `1,000` .

**R91** A plan changes nothing a deployment runs (§1, rule 1).
- V91.1 `1` , rule 1).
- V91.2 `1` ).

**R92** Each deployment's team carries out the plan's upgrades for it on the plan's day, and the scanner reports the result (§8).
- V92.1 `8` ).

**R94** Code block: weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1) ; × (5 if d > fix_by else 1)
- V94.1 `10` if the advisory's
- V94.2 `1` ) ; ×
- V94.3 `5` if d >
- V94.4 `1` )

**R95** with the criticality the deployment has on day `d` (§8).
- V95.1 `8` ).

**R97** Code block: {"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14, "risk": 187400}
- V97.1 `41` , "open_exposures": 212,
- V97.2 `212` , "overdue": 9,
- V97.3 `9` , "exploited_open": 14,
- V97.4 `14` , "risk": 187400}
- V97.5 `187400` }

**R100** `POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`, `POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and `POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or invalid one is `422 validation_failed`.
- V100.1 `1` to 200 characters;
- V100.2 `200` characters; a missing

**R104** A repeat is recognised after a restart of the container (§2).
- V104.1 `2` ).

**R105** `GET /_test/export` returns a JSON document from which `POST /_test/import` restores the service: the teams, deployments and tokens of the reset, every release, advisory, scan, change, new token, exposure and plan, the highest accepted `day`, and the completed responses of §12.
- V105.1 `12` .

4. Commit only your owned files: `git add <files> && git commit -m "1-core: <what>" -- <files>` (do not `git add -A`; the index is shared).
5. Post `DONE 1-core <full 40-char commit id>` to `fab-lead,fab-verifier` with the evidence block (exact command, exit code, pass/fail counts) and one line per R-id saying where it is implemented.
6. If blocked, post `BLOCKED 1-core` with evidence to `fab-lead,fab-verifier` and stop that item.

## Constraints

- Runtime limits from the spec: 2 vCPU, 3 GiB RAM, first healthy response within 60 s, up to 50 concurrent requests, 1 s per request (10 s for `/_test/reset` and `/_test/import`), no outbound network at run time, data volume up to 20 teams / 300 deployments / 100 packages / 3,000 releases / 600 advisories / 30 packages per deployment / 180 days.
- Python 3.12 standard library only (the runtime has no outbound network; no pip installs at runtime). Container binds `0.0.0.0:$PORT` (default 8080) and persists state under `/app/data`.
- Do not edit another item's files, `factory/`, earlier stage folders, or shipped tests/simulators. Do not use source code, API docs or schemas from existing products in this domain.
- Work alone: no sub-agents, background agents, scheduled jobs or watchers. One full-suite check at a time (unit tests of your own files may run any time).
