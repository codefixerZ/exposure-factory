# HANDOFF 4-core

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

### Stage 4 spec (the open stage)

# Exposure — Stage 4: revisions, late scans and accepted risk

The requirements of stages 1 to 3 continue to apply, with the changes below. Numbered
section references such as §3 and §9 refer to `stage-1.md`; named sections such as "Reading
the past" refer to `stage-3.md`.

This stage has six parts. The feed amends and withdraws advisories, and a new severity moves
fix-by days. The feed can learn late that an advisory has been exploited. A scan can arrive
late and change what the service knew about earlier days, and the operations team can read
what it knew about a day at an earlier time. A team can accept the risk of an exposure until
a day. And a team may fail to carry out an upgrade of a plan.

## Amendments and withdrawals

```
POST /advisories/{advisory_id}/amendments      feed
{"day": 12, "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}], "severity": 85}
→ 200 {"advisory": {...}}

POST /advisories/{advisory_id}/withdrawal      feed
{"day": 14}
→ 200 {"advisory": {...}}
```

An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7. From
then on, the advisory has the new values. A withdrawal carries `day` only. From then on, the
advisory exposes nothing. Both take an `Idempotency-Key` as in §12. Amending, withdrawing or flagging (§7) a withdrawn advisory
is `409 withdrawn`.

The advisory record shows its current `ranges` and `severity`, and always carries
`amended_day` (the day of its last amendment, or `null`) and `withdrawn_day` (or `null`).

## Exploits found late

```
POST /advisories/{advisory_id}/exploited      feed
{"day": 30, "since": 24}
→ 200 {"advisory": {..., "exploited_day": 24}}
```

A flag may carry `since`: the day from which the advisory has been exploited, an integer from
0 to the flag's `day`. Anything else is `422 validation_failed`. A `since` earlier than the
advisory's `published_day` is `409 before_publication`. The advisory's `exploited_day`
becomes `since`; without it, the flag's `day`, as in §7.

## Exposures over time

What a deployment runs and what an advisory covers can now change for earlier days, so §1
rule 2, §9 and rule 5 are restated by moment. Requests are ordered by `day`, and requests
with the same `day` by the order the service accepted them.

- A deployment runs, at a moment, what its last scan up to that moment reported.
- An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that
  moment, or those it was published with. It covers nothing before its publication or after
  its withdrawal.
- An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until
  the moment it stops. Its `opened_day` is the day of its first moment.

Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the
advisory's `severity` on the day read: the highest accepted `day`, or `as_of`.

An open exposure is one that holds now. "Reading the past" shows each day as it is known
now, including what a late scan received afterwards says about it.

## Late scans

A scan's `day` may be up to 14 lower than the highest accepted `day`. Any lower is
`409 stale_time`. Every other request keeps §3's rule. A scan with a lower `day` than another
scan of the same deployment changes what that deployment runs only until the later scan.
`last_scan_day` is the highest `day` among the deployment's scans.

## Reading what was known

`GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from
`as_of` up to the highest accepted `day`. Anything else, or `known` without `as_of`, is
`422 validation_failed`, checked after `as_of`. With `known`, the response shows day `as_of`
as the service knew it at the end of day `known`: as if the only requests made were those it
accepted before it first accepted a request with a `day` greater than `known`.

## Accepted risk

```
POST /acceptances       team (own deployments), ops
{"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 12}
→ 201 {"acceptance": {"deployment_id": "d1", "advisory_id": "A1", "from": 12, "until": 40}}
```

`until` is a day, at least `day`. An unknown deployment, or another team's to a team, is
`404 not_found`. An advisory to which the deployment has no open exposure, including an
unknown one, is `409 not_exposed`. An acceptance is idempotent as in §12.

An exposure is **accepted** on a day when an acceptance of its deployment and advisory has
`from` at most that day and `until` at least that day. Every exposure record carries
`accepted_until`: the highest `until` among the acceptances covering the day read, or
`null`. On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0.
Rule 4 does not count an exposure accepted on the plan's day.

## Upgrades that fail

A team may fail to carry out an upgrade of a plan. The deployment then runs what it ran
before, and the scanner reports a change only when there is one (§8).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-3 service. Its advisories
were never amended or withdrawn, there are no acceptances, and the quarter continues from
where the export left it. A response completed before the export is repeated exactly as it
was. After such an import, a scan dated before the highest `day` the document records is
`409 stale_time`, and `known` must also be at least that day; earlier is
`422 validation_failed`.

## A starting policy

The policy of stage 3 applies, with every open exposure accepted on the plan's day left off
the list.

### Stage 3 spec (still in force)

# Exposure — Stage 3: dependencies and reading the past

The stage-1 and stage-2 requirements continue to apply, with the changes below. Numbered
section references such as §3 and §10 refer to `stage-1.md`; named sections such as
"Versions" refer to `stage-2.md`.

This stage has three parts. A release says which versions of other packages it works with.
Exposures say which top-level packages bring the vulnerable one in. And the operations team
can read deployments, exposures and the summary as they stood at the end of an earlier day.

## Requirements

A release may carry `"requires"`: a list of up to 10 requirements, each naming another
package of the same ecosystem and a range of its versions:

```json
{"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3,
 "requires": [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]}
```

A release without `requires` requires nothing. Ranges are as in §3, in the ecosystem's order
("Versions"). A requirement names a package other than the release's own, at most once per
release. The package it names need not have a release yet. The release record always shows
`requires`, `[]` when there is none.

A package **requires** another on a deployment when the release of the version the deployment
runs lists it. The requirement **holds** when the deployment runs the required package at a
version inside the requirement's range.

## Top-level packages

A package a deployment runs is **top-level** when no other package the deployment runs
requires it. Every exposure gains `via`: the top-level packages from which the exposure's
package can be reached by following requirements between packages the deployment runs,
including the package itself when it is top-level. Each is named by its package name, in
package order, without repeats; the list is empty when no top-level package reaches it.

```json
{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "wren", "package": "libz",
 "version": "1.4.0", "via": ["api", "worker"], ...}
```

## Plans

Rule 3 of §1 gains a third sentence, and rule 4 is replaced:

3. … After a deployment's upgrades in a plan are carried out together, every requirement of
   an upgraded package holds, and so does every requirement on an upgraded package.
4. A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one
   deployment, which rule 3 allows to be added to the plan together, would close an open
   exposure.

A deployment's upgrades on one day are carried out at the same time.

For example, a deployment runs `libz`, `api` and `worker` at `1.0.0`. Both clients require
`libz` below `1.1.0`, and an advisory covers `libz` below `1.1.0`. The released `api 2.0.0`
requires `libz` at `1.1.0` or newer. The released `worker 2.0.0` requires `libz` from
`1.1.0` up to, but excluding, `2.0.0`. When the deployment has a window and three slots are
available, moving both clients to `2.0.0` and `libz` to `1.1.0` together closes the exposure,
so rule 4 requires a plan that takes fewer than three slots to close it. Moving to the also
released `libz 2.0.0` would break the worker's requirement. With two slots no set fits, and
the exposure may stay open.

## Reading the past

`GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from
0 to the highest accepted `day`. Anything else is `422 validation_failed`, checked after
`limit` and `after`.

With `as_of`, the response shows the fleet as it stood at the end of that day, after every
request whose `day` was at most `as_of`, and nothing later:

- The exposures are those open at the end of that day, with the `version` and `via` they had
  then. `exploited` is whether the advisory's `exploited_day` is at most `as_of`, and
  `overdue` whether `as_of` is greater than `fix_by`.
- The summary's `day` is `as_of`, and its counts and `risk` are worked out from those
  exposures with weights on that day (§11).

Every other query parameter of `GET /exposures` applies as without `as_of`.

`GET /deployments/{deployment_id}` accepts `as_of` too, with the same rule, and shows the
deployment as it stood at the end of that day: the criticality and windows it had then, what
its latest scan up to that day reported, and that scan's `day` as `last_scan_day` (`null`
when there was none).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-2 service. Its releases
require nothing, every package keeps its ecosystem, and the quarter continues from where the
export left it. A response completed before the export is repeated exactly as it was. After
such an import, `as_of` must also be at least the highest `day` the document records;
earlier is `422 validation_failed`.

## A starting policy

The policy of §14 applies, with one change: an upgrade is added only when rule 3 allows it
to be added to the plan; the version it moves to is the oldest that closes the exposure and
that rule 3 allows. An exposure that no such version closes is passed over. When a walk adds an
upgrade, walk the list again. When a walk adds nothing, take the first exposure on the list
that a set of upgrades of its deployment, which rule 3 allows to be added to the plan
together, would close; add such a set with the fewest upgrades and walk again. Stop when
there is none.

### Stage 2 spec (still in force)

# Exposure — Stage 2: ecosystems and the dashboard

The stage-1 requirements continue to apply, with the changes below. Numbered section
references such as §3 and §9 refer to `stage-1.md`.

This stage has six parts. Packages now come from several ecosystems, each with its own way
of writing and ordering versions. Upgrades of one package to one version share a slot. The
feed can yank a release, and a deployment can be frozen. The service can take over the state
of a stage-1 service. And operations gets a dashboard in the browser.

## Ecosystems

Every package belongs to an **ecosystem**: `plain`, `wren`, `heron` or `crane`. A package is
its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages,
each with its own releases and advisories. A deployment may run both.

A release, an advisory and each entry of a scan's `packages` may carry `"ecosystem"`. Without
it, the package is in `plain`. Any other value is `422 validation_failed`. Wherever §1-§14
speak of a package, they mean a package in its ecosystem.

Every record that names a package carries its ecosystem beside it:

```json
{"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}}
{"advisory": {"advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}}
{"deployment": {..., "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.9"}]}}
{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}
{"plan": {..., "upgrades": [{"deployment_id": "d1", "ecosystem": "heron", "package": "libz",
                             "version": "2.0"}]}}
```

A deployment's `packages` are in order of ecosystem name, then package name, each compared
as a string (§3).

`GET /exposures` takes one more optional query parameter, `ecosystem`: only the exposures of
packages in that ecosystem. Any other value is `422 validation_failed`.

## Versions

Each ecosystem has its own version text and its own order, below. Where a version is
expected (a release, a range, a scan), text that is not a version of the package's
ecosystem, or is longer than 64 characters, is `422 validation_failed`. A range's bounds are
in its advisory's ecosystem.

Two versions are **the same version** when neither is older than the other, even when they
are written differently. Every rule that compares versions uses this order, and every rule
about a released version means the same version, not the same text.

Records keep a version as the request that gave it wrote it: a release as released, ranges
as published, a deployment's `packages` and an exposure's `version` as the latest scan wrote
them, and an upgrade as the plan wrote it.

Below, a **number** is a non-negative integer written in decimal with at most 9 digits and no
leading zero (`0` itself is allowed). Strings compare character by character as in §3.

### plain

As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by
component.

### wren

`MAJOR.MINOR.PATCH`, optionally followed by `-` and a pre-release, optionally followed by `+`
and build metadata: `1.4.0`, `1.4.0-rc.2`, `1.4.0+exp.7`, `1.4.0-rc.2+exp.7`.

- `MAJOR`, `MINOR` and `PATCH` are numbers.
- A pre-release and build metadata are each one or more identifiers separated by dots. An
  identifier is one or more of the characters `0-9`, `A-Z`, `a-z` and `-`.
- A pre-release identifier made only of digits is numeric and must be a number. Any other
  identifier is alphanumeric.

Two `wren` versions compare by these rules, in order:

1. `MAJOR.MINOR.PATCH`, as in `plain`.
2. A version without a pre-release is newer than one with a pre-release.
3. Two pre-releases compare identifier by identifier from the left, at the first pair that
   differs: two numeric identifiers as numbers, two alphanumeric identifiers as strings, and
   a numeric identifier is newer than an alphanumeric one. A pre-release whose identifiers
   are all equal to the first identifiers of a longer one is older than it.
4. Build metadata is ignored.

### heron

An optional epoch and `!`, then a release, then at most one suffix: `2.0`, `1.4.2`, `1!0.3`,
`2.0rc1`, `2.0.post3`, `3.1.dev0`.

- The epoch is a number. A version without one has epoch 0.
- The release is one to five numbers separated by dots.
- The suffix is one of `a`, `b` or `rc` followed by a number, or `.post` or `.dev` followed
  by a number. Nothing else may follow the release.

Two `heron` versions compare by these rules, in order:

1. The epoch, as a number.
2. The release, component by component as numbers, the shorter one taken as followed by
   zeros.
3. The suffix: `.dev` is older than `a`, which is older than `b`, then `rc`, then no suffix,
   then `.post`.
4. Two suffixes of the same kind, by their number.

### crane

An optional epoch and `:`, then an upstream part, then optionally `-` and a revision:
`1.2`, `1.2-3`, `2:0.9~rc1-1`, `1.10+dfsg.1`.

- The epoch is a number. A version without one has epoch 0.
- The upstream part starts with a digit. The upstream part and the revision are each one or
  more of the characters `0-9`, `A-Z`, `a-z`, `.`, `+` and `~`. A run of digits in either is
  at most 9 digits long and may have leading zeros.
- A version without a revision has revision `0`.

Two `crane` versions compare by the epoch, as a number, then the upstream parts, then the
revisions. Two parts compare by splitting each, from the left, into alternating runs: a run
of characters that are not digits (perhaps empty), then a run of digits (perhaps empty), and
so on to the end. Runs compare in turn, at the first pair that differs:

- Two digit runs compare as numbers; an empty run is 0.
- Two non-digit runs compare character by character. In this order, `~` is older than the
  end of a run, which is older than any letter; letters are older than `.`, which is older
  than `+`. Letters compare as strings.

## Plans

In a plan, the upgrades of one `wren`, `heron` or `crane` package to the same version take
one slot together, on however many deployments. Each upgrade of a `plain` package takes a
slot of its own. Rules 3 and 4 of §1 count slots, not upgrades:

3. … A plan's upgrades take at most `slots` slots, with at most one upgrade per deployment
   and package.
4. A plan's upgrades take fewer than `slots` slots only when no further upgrade allowed by 3
   would close an open exposure.

Upgrades of `heron libz` to `2.0` on `d1`, `d2` and `d3` take one slot; an upgrade of
`heron libz` to `2.1` on `d4` takes a second, and one of `crane libz` to `2.0` a third.

## Yanked releases

```
POST /yanks      feed
{"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 9}
→ 200 {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}}
```

The feed yanks a release that should no longer be installed. `ecosystem` is optional, as
for a release; `version` names a released version, and the answer names that release as it
was released. A version that has not been released is `409 unknown_release`; a release
already yanked is `409 already_yanked`. A yank takes an `Idempotency-Key` as in §12.

From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released
versions that are not yanked. A scan may still report a yanked release.

## Freezes

```
POST /freezes      team (own deployments), ops
{"deployment_id": "d1", "from": 12, "until": 15, "day": 10}
→ 201 {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}}
```

`from` is a day, at least `day`; `until` is a day, at least `from`. An unknown deployment, or
another team's to a team, is `404 not_found`. A freeze takes an `Idempotency-Key` as in §12.

A deployment is frozen on every day from `from` to `until` of each of its freezes. On a day
it is frozen, a plan has no upgrade of it, whatever its windows (rule 3 of §1).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-1 service. Every package
in it is in `plain`, and the quarter continues from where the export left it. A response
completed before the export is repeated exactly as it was.

## Dashboard

`GET /dashboard` serves a page for the operations team and needs no token. It is served by
the service itself and loads nothing from any other host. Server-side and client-side rendering are both
permitted.

The page must expose the `data-testid` attributes below. Additional elements are permitted
and the visual design is the team's choice.

| `data-testid` | Element |
|---|---|
| `dashboard-token` | Text input for the ops token |
| `dashboard-open` | Button. Reads the fleet with the token in `dashboard-token` and shows it |
| `dashboard-refresh` | Button. Reads the fleet again, keeping the token and the ecosystem filter |
| `dashboard-error` | Visible, with a message, when the token is not the ops token. No part of the fleet is shown with it. Absent or hidden otherwise |
| `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` | The five fields of `GET /summary`, each as a plain decimal integer |
| `exposures-ecosystem` | `select` with five options, whose values are the empty string (every ecosystem) and the four ecosystems. Choosing one shows the matching exposures |
| `exposures` | Container. Its children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order |
| `exposure-{deployment_id}/{advisory_id}` | One exposure's row |
| `exposure-{deployment_id}/{advisory_id}-package` | The ecosystem and the package, as `heron libz` |
| `exposure-{deployment_id}/{advisory_id}-version` | The exposure's `version` |
| `exposure-{deployment_id}/{advisory_id}-due` | The exposure's `fix_by`, as a plain decimal integer |
| `exposure-{deployment_id}/{advisory_id}-state` | `exploited` when the exposure is exploited, else `overdue` when it is overdue, else `open` |

Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible.

## A starting policy

The policy of §14 applies, with every package in its ecosystem, every version compared in
that ecosystem's order, slots counted as in "Plans", no deployment frozen on the plan's day
and no yanked release. The version an upgrade moves to is the oldest that closes the
exposure and leaves the plan's upgrades taking at most `slots` slots; an exposure that no such version closes is passed over, and the walk goes on to the
end of the list. The upgrade it adds names the release as it was released.

### Stage 1 spec (still in force)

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

Stage 4 state and logic in `stage-4/core.py`: amendments and withdrawals of advisories, `since` on exploit flags, state by moment (requests ordered by day, then acceptance order; late scans up to 14 days below the highest accepted day), `known` reading (replay of the accepted-request journal in a scratch store), acceptances (`accepted_until`, not overdue and weight 0 while accepted, `Store.accepted_on`), import of a stage-3 export with its floor, persistence and export of all new state, idempotency of the new requests. Binding interface: `factory/work/stage-4/decisions.md` section core.py. Land acceptances and `Store.accepted_on` first and post `NOTE accepted_on landed <sha>` to `fab-optimiser,fab-lead`. Files owned: `stage-4/core.py`, `stage-4/versions.py`, `stage-4/graph.py`, `stage-4/tests/unit/test_core.py`, `stage-4/tests/unit/test_graph.py`. Persistence format changes must still open a stage-3 on-disk state, or start clean (no spec requirement); the container must survive a kill at any moment with every sent response still true.

Base commit: 09494c9a56b55b1faa0cf8ca5365bbd93de1bf35 (stage 4 folder = stage-3-final plus ledger/contract; contracts `factory/work/stage-2/decisions.md`, `factory/work/stage-3/decisions.md`, `factory/work/stage-4/decisions.md` (binding for stage 4), ledger `factory/work/stage-4/ledger.md`).

R-ids:

- R6 [Amendments and withdrawals] An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7.
- R7 [Amendments and withdrawals] A withdrawal carries `day` only.
- R9 [Amendments and withdrawals] Amending, withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`.
- R10 [Amendments and withdrawals] The advisory record shows its current `ranges` and `severity`, and always carries `amended_day` (the day of its last amendment, or `null`) and `withdrawn_day` (or `null`).
- R11 [Exploits found late] Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 30, "since": 24} ; → 200 {"advisory": {..., "exploited_day": 24}}
- R12 [Exploits found late] A flag may carry `since`: the day from which the advisory has been exploited, an integer from 0 to the flag's `day`.
- R13 [Exploits found late] Anything else is `422 validation_failed`.
- R14 [Exploits found late] A `since` earlier than the advisory's `published_day` is `409 before_publication`.
- R15 [Exploits found late] The advisory's `exploited_day` becomes `since`; without it, the flag's `day`, as in §7.
- R16 [Exposures over time] What a deployment runs and what an advisory covers can now change for earlier days, so §1 rule 2, §9 and rule 5 are restated by moment.
- R17 [Exposures over time] Requests are ordered by `day`, and requests with the same `day` by the order the service accepted them.
- R18 [Exposures over time] An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that moment, or those it was published with. It covers nothing before its publication or after its withdrawal.
- R19 [Exposures over time] An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of its first moment.
- R20 [Exposures over time] Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity` on the day read: the highest accepted `day`, or `as_of`.
- R21 [Exposures over time] An open exposure is one that holds now. "Reading the past" shows each day as it is known now, including what a late scan received afterwards says about it.
- R22 [Late scans] A scan's `day` may be up to 14 lower than the highest accepted `day`.
- R23 [Late scans] Any lower is `409 stale_time`.
- R24 [Late scans] Every other request keeps §3's rule.
- R25 [Late scans] A scan with a lower `day` than another scan of the same deployment changes what that deployment runs only until the later scan.
- R26 [Late scans] `last_scan_day` is the highest `day` among the deployment's scans.
- R27 [Reading what was known] `GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from `as_of` up to the highest accepted `day`.
- R29 [Reading what was known] With `known`, the response shows day `as_of` as the service knew it at the end of day `known`: as if the only requests made were those it accepted before it first accepted a request with a `day` greater than `known`.
- R31 [Accepted risk] `until` is a day, at least `day`.
- R32 [Accepted risk] An unknown deployment, or another team's to a team, is `404 not_found`.
- R33 [Accepted risk] An advisory to which the deployment has no open exposure, including an unknown one, is `409 not_exposed`.
- R34 [Accepted risk] An acceptance is idempotent as in §12.
- R35 [Accepted risk] An exposure is **accepted** on a day when an acceptance of its deployment and advisory has `from` at most that day and `until` at least that day.
- R36 [Accepted risk] Every exposure record carries `accepted_until`: the highest `until` among the acceptances covering the day read, or `null`.
- R37 [Accepted risk] On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0.
- R39 [Upgrades that fail] A team may fail to carry out an upgrade of a plan.
- R40 [Upgrades that fail] The deployment then runs what it ran before, and the scanner reports a change only when there is one (§8).
- R41 [Upgrades] `POST /_test/import` also accepts a document exported by the stage-3 service.
- R42 [Upgrades] Its advisories were never amended or withdrawn, there are no acceptances, and the quarter continues from where the export left it.
- R43 [Upgrades] A response completed before the export is repeated exactly as it was.
- R44 [Upgrades] After such an import, a scan dated before the highest `day` the document records is `409 stale_time`, and `known` must also be at least that day; earlier is `422 validation_failed`.
- R46 [Amendments and withdrawals] From then on, the advisory has the new values.
- R47 [Amendments and withdrawals] From then on, the advisory exposes nothing.
- R48 [Exposures over time] A deployment runs, at a moment, what its last scan up to that moment reported.

## Done means

1. Every R-id above is implemented in your owned files and covered by your unit tests; run `factory/.venv/env/bin/python -m pytest stage-4/tests/unit/test_core.py stage-4/tests/unit/test_graph.py` and quote the exact command, exit code and pass/fail counts.
2. `factory/bin/trivial-tests <your test file>` reports no trivial test.
3. Write your independent number readings at `factory/work/stage-4/readings/<your seat>.md` in the format `V<k>.<i> | op | number | unit | what it applies to` (`-` for op when the number is not a rule), one line per number for your R-ids, before opening anyone else's readings file. Numbers and source sentences for your R-ids:

**R6** An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7.
- V6.1 `7` .

**R9** Amending, withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`.
- V9.1 `7` ) a withdrawn

**R11** Code block: POST /advisories/{advisory_id}/exploited feed ; {"day": 30, "since": 24} ; → 200 {"advisory": {..., "exploited_day": 24}}
- V11.1 `30` , "since": 24}
- V11.2 `24` } ; →
- V11.3 `200` {"advisory": {..., "exploited_day":
- V11.4 `24` }}

**R12** A flag may carry `since`: the day from which the advisory has been exploited, an integer from 0 to the flag's `day`.
- V12.1 `0` to the flag's

**R15** The advisory's `exploited_day` becomes `since`; without it, the flag's `day`, as in §7.
- V15.1 `7` .

**R16** What a deployment runs and what an advisory covers can now change for earlier days, so §1 rule 2, §9 and rule 5 are restated by moment.
- V16.1 `1` rule 2, §9
- V16.2 `2` , §9 and
- V16.3 `9` and rule 5
- V16.4 `5` are restated by

**R19** An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of its first moment.
- V19.1 `2` starts to hold

**R20** Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity` on the day read: the highest accepted `day`, or `as_of`.
- V20.1 `5` becomes: an exposure's
- V20.2 `9` gives for the

**R22** A scan's `day` may be up to 14 lower than the highest accepted `day`.
- V22.1 `14` lower than the

**R24** Every other request keeps §3's rule.
- V24.1 `3` 's rule.

**R34** An acceptance is idempotent as in §12.
- V34.1 `12` .

**R37** On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0.
- V37.1 `11` ) is 0.
- V37.2 `0` .

**R40** The deployment then runs what it ran before, and the scanner reports a change only when there is one (§8).
- V40.1 `8` ).

4. Commit only your owned files: `git commit -m "<item>: <what>" -- <files>` (never `git add -A`; the index is shared).
5. Post `DONE <item> <full 40-char commit id>` to `fab-lead,fab-verifier` with the evidence block (exact commands, exit codes, pass/fail counts) and one line per R-id saying where it is implemented.
6. If blocked, post `BLOCKED <item>` with evidence to `fab-lead,fab-verifier` and stop that item.

## Constraints

- Runtime limits still in force (stage 1 §2): 2 vCPU, 3 GiB RAM, first healthy response within 60 s, up to 50 concurrent requests in flight, 1 s per request (10 s for `POST /_test/reset` and `POST /_test/import`), no outbound network at run time, disk kept across container restarts, data volume up to 20 teams / 300 deployments / 100 packages / 3,000 releases / 600 advisories / 30 packages per deployment / 180 days.
- Python 3.12 standard library only; no runtime downloads; container binds `0.0.0.0:$PORT` (default 8080) and persists state under `/app/data`. The dashboard loads nothing from any other host.
- Requirements of stages 1 to 3 continue in force where stage 4 does not change them. `stage-1/`, `stage-2/` and `stage-3/` must not be modified (stage 4 is open). Do not edit another item's files, `factory/` (except your owned readings file), shipped tests/simulators, or earlier stages' work folders.
- Do not use source code, API documentation or schemas from existing products in this domain.
- Work alone: no sub-agents, background agents, scheduled jobs or watchers. One full-suite check at a time; unit tests of your own files may run any time. Do not run `factory/bin/check-stage` yourself unless the Lead asks.
- Never copy expected values out of shipped test files or fixtures; write to the spec.
