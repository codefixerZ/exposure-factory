# Stage 2 coverage, weakest first

91 requirements: 0 without a check, 0 never red, 28 not exercised by the shipped tests; 12/12 faults caught at 9f42bfc65fe32738c0d99c8b82f540821216ca26

| R | Proof | Spec tests | In shipped tests | Requirement |
|---|---|---|---|---|
| R10 | only against empty-service | 1 | no | Every record that names a package carries its ecosystem beside it: |
| R11 | only against empty-service | 1 | no | Code block: {"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}} ; {"advisory":  |
| R12 | only against empty-service | 1 | no | A deployment's `packages` are in order of ecosystem name, then package name, each compared as a string (§3). |
| R13 | only against empty-service | 1 | no | `GET /exposures` takes one more optional query parameter, `ecosystem`: only the exposures of packages in that  |
| R62 | only against empty-service | 1 | no | A freeze takes an `Idempotency-Key` as in §12. |
| R86 | only against empty-service | 1 | no | A deployment may run both. |
| R87 | only against empty-service | 1 | no | A range's bounds are in its advisory's ecosystem. |
| R5 | only against empty-service | 1 | yes | A package is its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages, eac |
| R6 | only against empty-service | 1 | yes | A release, an advisory and each entry of a scan's `packages` may carry `"ecosystem"`. |
| R7 | only against empty-service | 1 | yes | Without it, the package is in `plain`. |
| R8 | only against empty-service | 1 | yes | Any other value is `422 validation_failed`. |
| R9 | only against empty-service | 1 | yes | Wherever §1-§14 speak of a package, they mean a package in its ecosystem. |
| R16 | only against empty-service | 1 | yes | Two versions are **the same version** when neither is older than the other, even when they are written differe |
| R17 | only against empty-service | 1 | yes | Every rule that compares versions uses this order, and every rule about a released version means the same vers |
| R18 | only against empty-service | 1 | yes | Records keep a version as the request that gave it wrote it: a release as released, ranges as published, a dep |
| R21 | only against empty-service | 1 | yes | As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by component. |
| R22 | only against empty-service | 1 | yes | `MAJOR.MINOR.PATCH`, optionally followed by `-` and a pre-release, optionally followed by `+` and build metada |
| R23 | only against empty-service | 1 | yes | `MAJOR`, `MINOR` and `PATCH` are numbers. |
| R24 | only against empty-service | 1 | yes | A pre-release and build metadata are each one or more identifiers separated by dots. An identifier is one or m |
| R25 | only against empty-service | 1 | yes | A pre-release identifier made only of digits is numeric and must be a number. Any other identifier is alphanum |
| R31 | only against empty-service | 1 | yes | An optional epoch and `!`, then a release, then at most one suffix: `2.0`, `1.4.2`, `1!0.3`, `2.0rc1`, `2.0.po |
| R32 | only against empty-service | 1 | yes | The epoch is a number. A version without one has epoch 0. |
| R33 | only against empty-service | 1 | yes | The release is one to five numbers separated by dots. |
| R34 | only against empty-service | 1 | yes | The suffix is one of `a`, `b` or `rc` followed by a number, or `.post` or `.dev` followed by a number. Nothing |
| R40 | only against empty-service | 1 | yes | An optional epoch and `:`, then an upstream part, then optionally `-` and a revision: `1.2`, `1.2-3`, `2:0.9~r |
| R41 | only against empty-service | 1 | yes | The upstream part starts with a digit. The upstream part and the revision are each one or more of the characte |
| R42 | only against empty-service | 1 | yes | A version without a revision has revision `0`. |
| R47 | only against empty-service | 1 | yes | In a plan, the upgrades of one `wren`, `heron` or `crane` package to the same version take one slot together,  |
| R48 | only against empty-service | 1 | yes | Each upgrade of a `plain` package takes a slot of its own. |
| R52 | only against empty-service | 1 | yes | Upgrades of `heron libz` to `2.0` on `d1`, `d2` and `d3` take one slot; an upgrade of `heron libz` to `2.1` on |
| R57 | only against empty-service | 1 | yes | A yank takes an `Idempotency-Key` as in §12. |
| R59 | only against empty-service | 1 | yes | Code block: POST /freezes team (own deployments), ops ; {"deployment_id": "d1", "from": 12, "until": 15, "day" |
| R60 | only against empty-service | 1 | yes | `from` is a day, at least `day`; `until` is a day, at least `from`. |
| R61 | only against empty-service | 1 | yes | An unknown deployment, or another team's to a team, is `404 not_found`. |
| R1 | red under a fault | 1 | no | Numbered section references such as §3 and §9 refer to `stage-1.md`. |
| R2 | red under a fault | 1 | no | This stage has six parts. |
| R3 | red under a fault | 1 | no | Packages now come from several ecosystems, each with its own way of writing and ordering versions. |
| R4 | red under a fault | 1 | no | Every package belongs to an **ecosystem**: `plain`, `wren`, `heron` or `crane`. |
| R63 | red under a fault | 1 | no | A deployment is frozen on every day from `from` to `until` of each of its freezes. |
| R65 | red under a fault | 1 | no | `POST /_test/import` also accepts a document exported by the stage-1 service. |
| R66 | red under a fault | 1 | no | Every package in it is in `plain`, and the quarter continues from where the export left it. |
| R67 | red under a fault | 1 | no | A response completed before the export is repeated exactly as it was. |
| R76 | red under a fault | 1 | no | `exposures-ecosystem` / `select` with five options, whose values are the empty string (every ecosystem) and th |
| R77 | red under a fault | 1 | no | `exposures` / Container. Its children are the exposure rows: the first 50 exposures of `GET /exposures` in the |
| R78 | red under a fault | 1 | no | `exposure-{deployment_id}/{advisory_id}` / One exposure's row |
| R79 | red under a fault | 1 | no | `exposure-{deployment_id}/{advisory_id}-package` / The ecosystem and the package, as `heron libz` |
| R80 | red under a fault | 1 | no | `exposure-{deployment_id}/{advisory_id}-version` / The exposure's `version` |
| R81 | red under a fault | 1 | no | `exposure-{deployment_id}/{advisory_id}-due` / The exposure's `fix_by`, as a plain decimal integer |
| R82 | red under a fault | 1 | no | `exposure-{deployment_id}/{advisory_id}-state` / `exploited` when the exposure is exploited, else `overdue` wh |
| R83 | red under a fault | 1 | no | Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible. |
| R88 | red under a fault | 1 | no | Runs compare in turn, at the first pair that differs: |
| R89 | red under a fault | 1 | no | A scan may still report a yanked release. |
| R90 | red under a fault | 1 | no | It is served by the service itself and loads nothing from any other host. |
| R91 | red under a fault | 1 | no | The stage-1 requirements continue to apply, with the changes below. |
| R64 | red under a fault | 2 | no | On a day it is frozen, a plan has no upgrade of it, whatever its windows (rule 3 of §1). |
| R14 | red under a fault | 1 | yes | Each ecosystem has its own version text and its own order, below. |
| R15 | red under a fault | 1 | yes | Where a version is expected (a release, a range, a scan), text that is not a version of the package's ecosyste |
| R19 | red under a fault | 1 | yes | Below, a **number** is a non-negative integer written in decimal with at most 9 digits and no leading zero (`0 |
| R20 | red under a fault | 1 | yes | Strings compare character by character as in §3. |
| R26 | red under a fault | 1 | yes | Two `wren` versions compare by these rules, in order: |
| R27 | red under a fault | 1 | yes | 1. `MAJOR.MINOR.PATCH`, as in `plain`. |
| R28 | red under a fault | 1 | yes | 2. A version without a pre-release is newer than one with a pre-release. |
| R29 | red under a fault | 1 | yes | 3. Two pre-releases compare identifier by identifier from the left, at the first pair that differs: two numeri |
| R30 | red under a fault | 1 | yes | 4. Build metadata is ignored. |
| R35 | red under a fault | 1 | yes | Two `heron` versions compare by these rules, in order: |
| R36 | red under a fault | 1 | yes | 1. The epoch, as a number. |
| R37 | red under a fault | 1 | yes | 2. The release, component by component as numbers, the shorter one taken as followed by zeros. |
| R38 | red under a fault | 1 | yes | 3. The suffix: `.dev` is older than `a`, which is older than `b`, then `rc`, then no suffix, then `.post`. |
| R39 | red under a fault | 1 | yes | 4. Two suffixes of the same kind, by their number. |
| R43 | red under a fault | 1 | yes | Two `crane` versions compare by the epoch, as a number, then the upstream parts, then the revisions. |
| R44 | red under a fault | 1 | yes | Two parts compare by splitting each, from the left, into alternating runs: a run of characters that are not di |
| R45 | red under a fault | 1 | yes | Two digit runs compare as numbers; an empty run is 0. |
| R46 | red under a fault | 1 | yes | Two non-digit runs compare character by character. In this order, `~` is older than the end of a run, which is |
| R53 | red under a fault | 1 | yes | Code block: POST /yanks feed ; {"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 9} ; → 200 |
| R54 | red under a fault | 1 | yes | The feed yanks a release that should no longer be installed. |
| R55 | red under a fault | 1 | yes | `ecosystem` is optional, as for a release; `version` names a released version, and the answer names that relea |
| R56 | red under a fault | 1 | yes | A version that has not been released is `409 unknown_release`; a release already yanked is `409 already_yanked |
| R68 | red under a fault | 1 | yes | `GET /dashboard` serves a page for the operations team and needs no token. |
| R69 | red under a fault | 1 | yes | The page must expose the `data-testid` attributes below. |
| R70 | red under a fault | 1 | yes | `data-testid` / Element |
| R71 | red under a fault | 1 | yes | `dashboard-token` / Text input for the ops token |
| R72 | red under a fault | 1 | yes | `dashboard-open` / Button. Reads the fleet with the token in `dashboard-token` and shows it |
| R73 | red under a fault | 1 | yes | `dashboard-refresh` / Button. Reads the fleet again, keeping the token and the ecosystem filter |
| R74 | red under a fault | 1 | yes | `dashboard-error` / Visible, with a message, when the token is not the ops token. No part of the fleet is show |
| R75 | red under a fault | 1 | yes | `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` / The fiv |
| R84 | red under a fault | 1 | yes | The policy of §14 applies, with every package in its ecosystem, every version compared in that ecosystem's ord |
| R85 | red under a fault | 1 | yes | The version an upgrade moves to is the oldest that closes the exposure and leaves the plan's upgrades taking a |
| R49 | red under a fault | 2 | yes | Rules 3 and 4 of §1 count slots, not upgrades: |
| R51 | red under a fault | 2 | yes | 4. A plan's upgrades take fewer than `slots` slots only when no further upgrade allowed by 3 would close an op |
| R58 | red under a fault | 2 | yes | From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released versions that are  |
| R50 | red under a fault | 3 | yes | 3. … A plan's upgrades take at most `slots` slots, with at most one upgrade per deployment and package. |
