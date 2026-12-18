# Stage 2 ledger

Spec: `/Users/kojca/darkfactory-run/kickoff/challenges/exposure/spec/stage-2.md` (85 requirement lines found by factory/bin/ledger; the Lead adds any it missed, see skipped.md, and assigns each to a work item).

Status: open | handed | done | reviewed | rejected | accepted

| R | Section | Requirement | Item | Owner | Status | Evidence |
|---|---|---|---|---|---|---|
| R1 | Exposure — Stage 2: ecosystems and the dashboard | Numbered section references such as §3 and §9 refer to `stage-1.md`. | 2-core | builder-a | handed |  |
| R2 | Exposure — Stage 2: ecosystems and the dashboard | This stage has six parts. | 2-core | builder-a | handed |  |
| R3 | Exposure — Stage 2: ecosystems and the dashboard | Packages now come from several ecosystems, each with its own way of writing and ordering versions. | 2-core | builder-a | handed |  |
| R4 | Ecosystems | Every package belongs to an **ecosystem**: `plain`, `wren`, `heron` or `crane`. | 2-core | builder-a | handed |  |
| R5 | Ecosystems | A package is its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages, each with its own releases and advisories. | 2-core | builder-a | handed |  |
| R6 | Ecosystems | A release, an advisory and each entry of a scan's `packages` may carry `"ecosystem"`. | 2-core | builder-a | handed |  |
| R7 | Ecosystems | Without it, the package is in `plain`. | 2-core | builder-a | handed |  |
| R8 | Ecosystems | Any other value is `422 validation_failed`. | 2-core | builder-a | handed |  |
| R9 | Ecosystems | Wherever §1-§14 speak of a package, they mean a package in its ecosystem. | 2-core | builder-a | handed |  |
| R10 | Ecosystems | Every record that names a package carries its ecosystem beside it: | 2-core | builder-a | handed |  |
| R11 | Ecosystems | Code block: {"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}} ; {"advisory": {"advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}} ; {"deployment": {..., "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.9"}]}} ; {"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...} ; {"plan": {..., "upgrades": [{"deployment_id": "d1", "ecosystem": "heron", "package": "libz", ; "version": "2.0"}]}} | 2-core | builder-a | handed |  |
| R12 | Ecosystems | A deployment's `packages` are in order of ecosystem name, then package name, each compared as a string (§3). | 2-core | builder-a | handed |  |
| R13 | Ecosystems | `GET /exposures` takes one more optional query parameter, `ecosystem`: only the exposures of packages in that ecosystem. | 2-core | builder-a | handed |  |
| R14 | Versions | Each ecosystem has its own version text and its own order, below. | 2-core | builder-a | handed |  |
| R15 | Versions | Where a version is expected (a release, a range, a scan), text that is not a version of the package's ecosystem, or is longer than 64 characters, is `422 validation_failed`. | 2-core | builder-a | handed |  |
| R16 | Versions | Two versions are **the same version** when neither is older than the other, even when they are written differently. | 2-core | builder-a | handed |  |
| R17 | Versions | Every rule that compares versions uses this order, and every rule about a released version means the same version, not the same text. | 2-core | builder-a | handed |  |
| R18 | Versions | Records keep a version as the request that gave it wrote it: a release as released, ranges as published, a deployment's `packages` and an exposure's `version` as the latest scan wrote them, and an upgrade as the plan wrote it. | 2-core | builder-a | handed |  |
| R19 | Versions | Below, a **number** is a non-negative integer written in decimal with at most 9 digits and no leading zero (`0` itself is allowed). | 2-core | builder-a | handed |  |
| R20 | Versions | Strings compare character by character as in §3. | 2-core | builder-a | handed |  |
| R21 | plain | As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by component. | 2-core | builder-a | handed |  |
| R22 | wren | `MAJOR.MINOR.PATCH`, optionally followed by `-` and a pre-release, optionally followed by `+` and build metadata: `1.4.0`, `1.4.0-rc.2`, `1.4.0+exp.7`, `1.4.0-rc.2+exp.7`. | 2-core | builder-a | handed |  |
| R23 | wren | `MAJOR`, `MINOR` and `PATCH` are numbers. | 2-core | builder-a | handed |  |
| R24 | wren | A pre-release and build metadata are each one or more identifiers separated by dots. An identifier is one or more of the characters `0-9`, `A-Z`, `a-z` and `-`. | 2-core | builder-a | handed |  |
| R25 | wren | A pre-release identifier made only of digits is numeric and must be a number. Any other identifier is alphanumeric. | 2-core | builder-a | handed |  |
| R26 | wren | Two `wren` versions compare by these rules, in order: | 2-core | builder-a | handed |  |
| R27 | wren | 1. `MAJOR.MINOR.PATCH`, as in `plain`. | 2-core | builder-a | handed |  |
| R28 | wren | 2. A version without a pre-release is newer than one with a pre-release. | 2-core | builder-a | handed |  |
| R29 | wren | 3. Two pre-releases compare identifier by identifier from the left, at the first pair that differs: two numeric identifiers as numbers, two alphanumeric identifiers as strings, and a numeric identifier is newer than an alphanumeric one. A pre-release whose identifiers are all equal to the first identifiers of a longer one is older than it. | 2-core | builder-a | handed |  |
| R30 | wren | 4. Build metadata is ignored. | 2-core | builder-a | handed |  |
| R31 | heron | An optional epoch and `!`, then a release, then at most one suffix: `2.0`, `1.4.2`, `1!0.3`, `2.0rc1`, `2.0.post3`, `3.1.dev0`. | 2-core | builder-a | handed |  |
| R32 | heron | The epoch is a number. A version without one has epoch 0. | 2-core | builder-a | handed |  |
| R33 | heron | The release is one to five numbers separated by dots. | 2-core | builder-a | handed |  |
| R34 | heron | The suffix is one of `a`, `b` or `rc` followed by a number, or `.post` or `.dev` followed by a number. Nothing else may follow the release. | 2-core | builder-a | handed |  |
| R35 | heron | Two `heron` versions compare by these rules, in order: | 2-core | builder-a | handed |  |
| R36 | heron | 1. The epoch, as a number. | 2-core | builder-a | handed |  |
| R37 | heron | 2. The release, component by component as numbers, the shorter one taken as followed by zeros. | 2-core | builder-a | handed |  |
| R38 | heron | 3. The suffix: `.dev` is older than `a`, which is older than `b`, then `rc`, then no suffix, then `.post`. | 2-core | builder-a | handed |  |
| R39 | heron | 4. Two suffixes of the same kind, by their number. | 2-core | builder-a | handed |  |
| R40 | crane | An optional epoch and `:`, then an upstream part, then optionally `-` and a revision: `1.2`, `1.2-3`, `2:0.9~rc1-1`, `1.10+dfsg.1`. | 2-core | builder-a | handed |  |
| R41 | crane | The upstream part starts with a digit. The upstream part and the revision are each one or more of the characters `0-9`, `A-Z`, `a-z`, `.`, `+` and `~`. A run of digits in either is at most 9 digits long and may have leading zeros. | 2-core | builder-a | handed |  |
| R42 | crane | A version without a revision has revision `0`. | 2-core | builder-a | handed |  |
| R43 | crane | Two `crane` versions compare by the epoch, as a number, then the upstream parts, then the revisions. | 2-core | builder-a | handed |  |
| R44 | crane | Two parts compare by splitting each, from the left, into alternating runs: a run of characters that are not digits (perhaps empty), then a run of digits (perhaps empty), and so on to the end. | 2-core | builder-a | handed |  |
| R45 | crane | Two digit runs compare as numbers; an empty run is 0. | 2-core | builder-a | handed |  |
| R46 | crane | Two non-digit runs compare character by character. In this order, `~` is older than the end of a run, which is older than any letter; letters are older than `.`, which is older than `+`. Letters compare as strings. | 2-core | builder-a | handed |  |
| R47 | Plans | In a plan, the upgrades of one `wren`, `heron` or `crane` package to the same version take one slot together, on however many deployments. | 2-planner | optimiser | handed |  |
| R48 | Plans | Each upgrade of a `plain` package takes a slot of its own. | 2-planner | optimiser | handed |  |
| R49 | Plans | Rules 3 and 4 of §1 count slots, not upgrades: | 2-planner | optimiser | handed |  |
| R50 | Plans | 3. … A plan's upgrades take at most `slots` slots, with at most one upgrade per deployment and package. | 2-planner | optimiser | handed |  |
| R51 | Plans | 4. A plan's upgrades take fewer than `slots` slots only when no further upgrade allowed by 3 would close an open exposure. | 2-planner | optimiser | handed |  |
| R52 | Plans | Upgrades of `heron libz` to `2.0` on `d1`, `d2` and `d3` take one slot; an upgrade of `heron libz` to `2.1` on `d4` takes a second, and one of `crane libz` to `2.0` a third. | 2-planner | optimiser | handed |  |
| R53 | Yanked releases | Code block: POST /yanks feed ; {"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 9} ; → 200 {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}} | 2-core | builder-a | handed |  |
| R54 | Yanked releases | The feed yanks a release that should no longer be installed. | 2-core | builder-a | handed |  |
| R55 | Yanked releases | `ecosystem` is optional, as for a release; `version` names a released version, and the answer names that release as it was released. | 2-core | builder-a | handed |  |
| R56 | Yanked releases | A version that has not been released is `409 unknown_release`; a release already yanked is `409 already_yanked`. | 2-core | builder-a | handed |  |
| R57 | Yanked releases | A yank takes an `Idempotency-Key` as in §12. | 2-http | builder-b | handed |  |
| R58 | Yanked releases | From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released versions that are not yanked. | 2-planner | optimiser | handed |  |
| R59 | Freezes | Code block: POST /freezes team (own deployments), ops ; {"deployment_id": "d1", "from": 12, "until": 15, "day": 10} ; → 201 {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}} | 2-core | builder-a | handed |  |
| R60 | Freezes | `from` is a day, at least `day`; `until` is a day, at least `from`. | 2-core | builder-a | handed |  |
| R61 | Freezes | An unknown deployment, or another team's to a team, is `404 not_found`. | 2-core | builder-a | handed |  |
| R62 | Freezes | A freeze takes an `Idempotency-Key` as in §12. | 2-http | builder-b | handed |  |
| R63 | Freezes | A deployment is frozen on every day from `from` to `until` of each of its freezes. | 2-core | builder-a | handed |  |
| R64 | Freezes | On a day it is frozen, a plan has no upgrade of it, whatever its windows (rule 3 of §1). | 2-planner | optimiser | handed |  |
| R65 | Upgrades | `POST /_test/import` also accepts a document exported by the stage-1 service. | 2-core | builder-a | handed |  |
| R66 | Upgrades | Every package in it is in `plain`, and the quarter continues from where the export left it. | 2-core | builder-a | handed |  |
| R67 | Upgrades | A response completed before the export is repeated exactly as it was. | 2-core | builder-a | handed |  |
| R68 | Dashboard | `GET /dashboard` serves a page for the operations team and needs no token. | 2-http | builder-b | handed |  |
| R69 | Dashboard | The page must expose the `data-testid` attributes below. | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R70 | Dashboard | `data-testid` \| Element | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R71 | Dashboard | `dashboard-token` \| Text input for the ops token | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R72 | Dashboard | `dashboard-open` \| Button. Reads the fleet with the token in `dashboard-token` and shows it | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R73 | Dashboard | `dashboard-refresh` \| Button. Reads the fleet again, keeping the token and the ecosystem filter | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R74 | Dashboard | `dashboard-error` \| Visible, with a message, when the token is not the ops token. No part of the fleet is shown with it. Absent or hidden otherwise | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R75 | Dashboard | `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` \| The five fields of `GET /summary`, each as a plain decimal integer | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R76 | Dashboard | `exposures-ecosystem` \| `select` with five options, whose values are the empty string (every ecosystem) and the four ecosystems. Choosing one shows the matching exposures | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R77 | Dashboard | `exposures` \| Container. Its children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R78 | Dashboard | `exposure-{deployment_id}/{advisory_id}` \| One exposure's row | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R79 | Dashboard | `exposure-{deployment_id}/{advisory_id}-package` \| The ecosystem and the package, as `heron libz` | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R80 | Dashboard | `exposure-{deployment_id}/{advisory_id}-version` \| The exposure's `version` | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R81 | Dashboard | `exposure-{deployment_id}/{advisory_id}-due` \| The exposure's `fix_by`, as a plain decimal integer | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R82 | Dashboard | `exposure-{deployment_id}/{advisory_id}-state` \| `exploited` when the exposure is exploited, else `overdue` when it is overdue, else `open` | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R83 | Dashboard | Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible. | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R84 | A starting policy | The policy of §14 applies, with every package in its ecosystem, every version compared in that ecosystem's order, slots counted as in "Plans", no deployment frozen on the plan's day and no yanked release. | 2-planner | optimiser | handed |  |
| R85 | A starting policy | The version an upgrade moves to is the oldest that closes the exposure and leaves the plan's upgrades taking at most `slots` slots; an exposure that no such version closes is passed over, and the walk goes on to the end of the list. | 2-planner | optimiser | handed |  |
| R86 | Ecosystems | A deployment may run both. | 2-core | builder-a | handed |  |
| R87 | Versions | A range's bounds are in its advisory's ecosystem. | 2-core | builder-a | handed |  |
| R88 | crane | Runs compare in turn, at the first pair that differs: | 2-core | builder-a | handed |  |
| R89 | Yanked releases | A scan may still report a yanked release. | 2-core | builder-a | handed |  |
| R90 | Dashboard | It is served by the service itself and loads nothing from any other host. | 2-dashboard | builder-b | done | 085a718a383ff580f64bd1ff2f27ba641eb8c6d1; 12 dashboard unit tests passed; pending Verifier review |
| R91 | Exposure — Stage 2: ecosystems and the dashboard | The stage-1 requirements continue to apply, with the changes below. | 2-core | builder-a | handed |  |
